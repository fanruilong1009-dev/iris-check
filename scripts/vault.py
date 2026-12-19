"""Local account-scoped settings, profile slots and opt-in history."""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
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

    def apply(self, uid, mode, slot, code):
        require(
            uid in self.profiles() and slot in SLOTS and mode in ("e", "c", "l"),
            "用户或模板无效",
        )
        entropy = (
            ("iris-camera-v1-" if uid == DEFAULT else "iris-camera-v2-" + uid + "-")
            + slot
        ).encode()
        if mode == "e":
            sealed = protect(np.packbits(code).tobytes(), entropy)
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
        if uid == DEFAULT:
            sealed = self.legacy(slot).read_bytes()
        else:
            row = self.db.execute(
                "SELECT sealed FROM templates WHERE profile=? AND slot=?", (uid, slot)
            ).fetchone()
            if row is None:
                raise FileNotFoundError
            sealed = row[0]
        raw = protect(sealed, entropy, True)
        require(len(raw) * 8 == code.size, "模板格式不正确")
        ref = (
            np.unpackbits(np.frombuffer(raw, np.uint8)).astype(bool).reshape(code.shape)
        )
        score = distance(ref, code)
        msg = f"汉明距离  {score:.4f}"
        try:
            if self.settings()["history"]:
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
        sealed = protect(json.dumps(fields).encode(), ("history-" + uid).encode())
        with self.db:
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
