"""Local account-scoped settings, profile slots and opt-in history."""

import json
import math
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
from cryptography.exceptions import InvalidTag
from iris import distance, require

DEFAULT = "default"
ENGINES = (
    "经典 · 自动定位",
    "经典 · 手动居中",
    "AI 分割 · 单眼居中",
    "AI 快速 · 单眼居中",
)
SLOTS = {
    prefix + eye: f"{name}  ·  {side}"
    for prefix, name in (("", "经典"), ("ai-", "AI 标准"), ("fast-", "AI 快速"))
    for eye, side in (("l", "左眼"), ("r", "右眼"))
}
DEFAULTS = {"camera": 0, "engine": 0, "eye": 0, "metrics": 1, "history": 0}
LIMITS = {"camera": 15, "engine": 3, "eye": 1, "metrics": 1, "history": 1}
HISTORY_LIMIT = 100
CODE_SHAPE = (193, 512)
MAX_BLOB = 65536
MAX_FAILURES = 5
COOLDOWN = 60
# Retry accounting only. No identity decision is made at this value.
RETRY_DISTANCE = 0.32


def validate_code(code):
    require(
        isinstance(code, np.ndarray)
        and code.shape == CODE_SHAPE
        and code.dtype == np.bool_
        and code[0].sum() >= 150,
        "模板尺寸或可见区域无效",
    )


def binding(uid, slot):
    require(slot in SLOTS, "模板无效")
    prefix = "iris-camera-v1-" if uid == DEFAULT else f"iris-camera-v2-{uid}-"
    return (prefix + slot).encode()


def protect(data, entropy, decrypt=False):
    import win32crypt as dp
    from pywintypes import error as DPError

    try:
        if decrypt:
            return dp.CryptUnprotectData(data, entropy, None, None, 1)[1]
        return dp.CryptProtectData(data, "IrisCheck", entropy, None, None, 1)
    except DPError as exc:
        raise OSError("Windows DPAPI 操作失败") from exc


class Vault:
    def __init__(self, root):
        self.root = root
        if root is not None:
            root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "profiles.sqlite3" if root else ":memory:")
        try:
            if self.db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("本地数据库完整性检查失败")
            self.initialize()
        except sqlite3.Error:
            self.db.close()
            raise

    def initialize(self):
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
        INSERT OR IGNORE INTO profiles VALUES ('default','默认用户');
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS templates(
            profile TEXT REFERENCES profiles(id) ON DELETE CASCADE,
            slot TEXT, sealed BLOB NOT NULL, PRIMARY KEY(profile,slot));
        CREATE TABLE IF NOT EXISTS history(
            seq INTEGER PRIMARY KEY, profile TEXT REFERENCES profiles(id) ON DELETE CASCADE,
            sealed BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS retries(
            profile TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
            failures INTEGER NOT NULL, until REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS recent ON history(profile,seq);
        """)

    @classmethod
    def local(cls):
        return cls(Path(os.environ["LOCALAPPDATA"]) / "IrisCheck")

    def profiles(self):
        return dict(self.db.execute("SELECT id,name FROM profiles ORDER BY rowid"))

    def save_profile(self, name, uid=None):
        name = name.strip()
        require(
            1 <= len(name) <= 16
            and name.isprintable()
            and not any(c in name for c in "<>&"),
            "昵称须为 1 至 16 个可显示字符，不能含 < > &",
        )
        try:
            with self.db:
                if uid is None:
                    uid = uuid4().hex
                    self.db.execute("INSERT INTO profiles VALUES (?,?)", (uid, name))
                else:
                    require(uid in self.profiles(), "用户不存在")
                    self.db.execute(
                        "UPDATE profiles SET name=? WHERE id=?", (name, uid)
                    )
        except sqlite3.IntegrityError as exc:
            raise ValueError("昵称已存在") from exc
        return uid

    def remove_profile(self, uid):
        require(uid != DEFAULT, "默认用户不能删除")
        with self.db:
            self.db.execute("DELETE FROM profiles WHERE id=?", (uid,))

    def settings(self):
        result = DEFAULTS.copy()
        for key, value in self.db.execute("SELECT key,value FROM settings"):
            if key in LIMITS and type(value) is int and 0 <= value <= LIMITS[key]:
                result[key] = value
        return result

    def configure(self, values):
        require(
            all(
                k in LIMITS and type(v) is int and 0 <= v <= LIMITS[k]
                for k, v in values.items()
            ),
            "设置无效",
        )
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO settings VALUES (?,?)", values.items()
            )

    def legacy(self, slot):
        require(slot in SLOTS and self.root is not None, "模板位置无效")
        return self.root / (slot + ".bin")

    def slots(self, uid):
        if uid == DEFAULT:
            return {key for key in SLOTS if self.root and self.legacy(key).is_file()}
        return {
            s
            for (s,) in self.db.execute(
                "SELECT slot FROM templates WHERE profile=?", (uid,)
            )
        }

    def revoke(self, uid, slot):
        require(slot in SLOTS, "模板无效")
        if uid == DEFAULT:
            self.legacy(slot).unlink()
        else:
            with self.db:
                self.db.execute(
                    "DELETE FROM templates WHERE profile=? AND slot=?", (uid, slot)
                )

    def read_template(self, uid, slot):
        entropy = binding(uid, slot)
        if uid == DEFAULT:
            with self.legacy(slot).open("rb") as f:
                sealed = f.read(MAX_BLOB + 1)
        else:
            row = self.db.execute(
                "SELECT substr(sealed,1,?) FROM templates WHERE profile=? AND slot=?",
                (MAX_BLOB + 1, uid, slot),
            ).fetchone()
            if row is None:
                raise FileNotFoundError
            sealed = row[0]
        require(
            isinstance(sealed, bytes) and 0 < len(sealed) <= MAX_BLOB,
            "加密模板大小或类型异常",
        )
        try:
            raw = protect(sealed, entropy, True)
        except (InvalidTag, OSError, ValueError) as exc:
            raise ValueError("模板校验失败，请检查当前账户或备份") from exc
        require(len(raw) * 8 == math.prod(CODE_SHAPE), "模板长度异常")
        code = (
            np.unpackbits(np.frombuffer(raw, np.uint8)).astype(bool).reshape(CODE_SHAPE)
        )
        validate_code(code)
        return code

    def audit(self, uid):
        return {s: result[0] for s, result in self.inspect_slots(uid).items()}

    def inspect_slots(self, uid):
        status = {}
        for slot in self.slots(uid):
            try:
                code = self.read_template(uid, slot)
                status[slot] = ("校验通过", f"{int(code[0].sum())} / {code.shape[1]}")
            except (OSError, ValueError, ImportError):
                status[slot] = ("异常或不可读", "—")
        return status

    def throttle(self, uid):
        row = self.db.execute(
            "SELECT failures,until FROM retries WHERE profile=?", (uid,)
        ).fetchone()
        if row is None:
            return 0, 0
        count, until = row
        require(
            type(count) is int
            and 1 <= count <= MAX_FAILURES
            and isinstance(until, (float, int))
            and math.isfinite(until)
            and (until > 0 if count == MAX_FAILURES else until == 0),
            "重试状态异常",
        )
        if until:
            left = math.ceil(until - time.time())
            return (count, left) if left > 0 else (0, 0)
        return count, 0

    def check_retry(self, uid):
        count, left = self.throttle(uid)
        require(not left, f"此档案暂停比对，请在 {left} 秒后重试")
        return count

    def attempt(self, uid, failed):
        # Recheck while holding the write lock before disclosing a distance.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            count = self.check_retry(uid)
            if not failed:
                self.db.execute("DELETE FROM retries WHERE profile=?", (uid,))
                return ""
            count += 1
            until = time.time() + COOLDOWN if count == MAX_FAILURES else 0
            self.db.execute(
                "INSERT OR REPLACE INTO retries VALUES (?,?,?)", (uid, count, until)
            )
            if until:
                return f" · 暂停比对 {COOLDOWN} 秒"
            return f" · 失败 {count}/{MAX_FAILURES}"

    def apply(self, uid, mode, slot, code):
        require(
            uid in self.profiles() and slot in SLOTS and mode in ("e", "c", "l"),
            "用户或模板无效",
        )
        validate_code(code)
        if mode == "e":
            sealed = protect(np.packbits(code).tobytes(), binding(uid, slot))
            if uid == DEFAULT:
                with self.legacy(slot).open("xb") as f:
                    f.write(sealed)
            else:
                with self.db:
                    cur = self.db.execute(
                        "INSERT OR IGNORE INTO templates VALUES (?,?,?)",
                        (uid, slot, sealed),
                    )
                    if not cur.rowcount:
                        raise FileExistsError
            return "模板已加密保存"
        self.check_retry(uid)
        ref = self.read_template(uid, slot)
        try:
            score = distance(ref, code)
        except ValueError as exc:
            raise ValueError(str(exc) + self.attempt(uid, True)) from exc
        high = score > RETRY_DISTANCE
        suffix = self.attempt(uid, high)
        msg = f"汉明距离  {score:.4f}" + (" · 距离偏高" if high else "") + suffix
        try:
            self.record(uid, mode, slot, score)
        except (OSError, sqlite3.Error, ImportError):
            msg += "（历史未保存）"
        return msg

    def record(self, uid, mode, slot, score):
        fields = [
            datetime.now().astimezone().isoformat(timespec="seconds"),
            mode,
            slot,
            round(score, 4),
        ]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not self.settings()["history"]:
                return
            sealed = protect(json.dumps(fields).encode(), ("history-" + uid).encode())
            self.db.execute(
                "INSERT INTO history(profile,sealed) VALUES (?,?)", (uid, sealed)
            )
            self.db.execute(
                """DELETE FROM history WHERE profile=? AND seq NOT IN
               (SELECT seq FROM history WHERE profile=? ORDER BY seq DESC LIMIT ?)""",
                (uid, uid, HISTORY_LIMIT),
            )

    def history(self, uid):
        rows = self.db.execute(
            "SELECT sealed FROM history WHERE profile=? ORDER BY seq DESC LIMIT ?",
            (uid, HISTORY_LIMIT),
        )
        return [
            json.loads(protect(blob, ("history-" + uid).encode(), True))
            for (blob,) in rows
        ]

    def clear_history(self, uid):
        with self.db:
            self.db.execute("DELETE FROM history WHERE profile=?", (uid,))

    def history_counts(self, uid):
        total, selected = self.db.execute(
            "SELECT count(*),count(CASE WHEN profile=? THEN 1 END) FROM history", (uid,)
        ).fetchone()
        return selected, total

    def disable_and_clear_history(self):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES ('history',0)")
            self.db.execute("DELETE FROM history")
