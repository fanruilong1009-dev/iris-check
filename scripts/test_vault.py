"""Only temporary, procedural test data. Windows runs the actual DPAPI adapter."""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vault
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from demo import eye
from scan import analyze
from vault import DEFAULT, DEFAULTS, HISTORY_LIMIT, MAX_BLOB, Vault, binding


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault = Vault(self.root)
        self.addCleanup(self.vault.db.close)
        self.code = analyze(eye()[:, :, 1]).code
        if sys.platform != "win32":
            cipher = AESGCM(AESGCM.generate_key(bit_length=256))

            def substitute(data, entropy, decrypt=False):
                if decrypt:
                    return cipher.decrypt(data[:12], data[12:], entropy)
                nonce = os.urandom(12)
                return nonce + cipher.encrypt(nonce, data, entropy)

            adapter = patch("vault.protect", substitute)
            adapter.start()
            self.addCleanup(adapter.stop)

    def test_broken_database_untouched(self):
        folder = self.root / "damaged"
        folder.mkdir()
        db = folder / "profiles.sqlite3"
        original = b"invalid file" * 60
        db.write_bytes(original)
        with self.assertRaises(sqlite3.DatabaseError):
            Vault(folder)
        self.assertEqual(db.read_bytes(), original)

    def test_profiles(self):
        v = self.vault
        a = v.save_profile("A")
        b = v.save_profile("B")
        with self.assertRaises(ValueError):
            v.save_profile("a")
        with self.assertRaises(ValueError):
            v.save_profile(" ")
        with self.assertRaises(ValueError):
            v.remove_profile(DEFAULT)
        for uid in (a, b, DEFAULT):
            v.apply(uid, "e", "fast-l", self.code)
            with self.assertRaises(FileExistsError):
                v.apply(uid, "e", "fast-l", self.code)
            with self.assertRaises(FileNotFoundError):
                v.apply(uid, "c", "l", self.code)
            self.assertEqual(v.slots(uid), {"fast-l"})
        self.assertTrue((self.root / "fast-l.bin").is_file())
        v.save_profile("new", a)
        self.assertIn("0.0000", v.apply(a, "c", "fast-l", self.code))
        v.revoke(a, "fast-l")
        self.assertFalse(v.slots(a))
        self.assertTrue(v.slots(b))
        v.configure({"history": 1})
        v.apply(b, "l", "fast-l", self.code)
        v.remove_profile(b)
        self.assertNotIn(b, v.profiles())
        self.assertFalse(v.slots(b) or v.history(b))
        v.revoke(DEFAULT, "fast-l")
        self.assertFalse((self.root / "fast-l.bin").exists())

    def test_retention(self):
        v = self.vault
        a = v.save_profile("测试")
        v.apply(a, "e", "r", self.code)
        v.apply(a, "c", "r", self.code)
        self.assertEqual(v.history(a), [])
        v.configure({"history": 1})
        for n in range(HISTORY_LIMIT + 3):
            v.record(a, "c", "r", n / 1000)
        self.assertEqual(len(v.history(a)), 100)
        self.assertEqual(v.history(a)[-1][-1], 0.003)
        v.apply(a, "l", "r", self.code)
        self.assertEqual(v.history(a)[0][1:], ["l", "r", 0.0])
        v.configure({"history": 0})
        v.apply(a, "c", "r", self.code)
        self.assertEqual(v.history(a)[0][1], "l")
        v.clear_history(a)
        self.assertFalse(v.history(a))
        self.assertTrue(v.slots(a))

    def test_retry_persistence_and_expiry(self):
        v = self.vault
        uid = v.save_profile("A")
        for slot in ("l", "fast-r"):
            v.apply(uid, "e", slot, self.code)
        other = Vault(self.root)
        self.addCleanup(other.db.close)
        with patch("vault.time.time", return_value=1000) as clock:
            with patch("vault.distance", return_value=0.3201):
                for i in range(5):
                    msg = v.apply(uid, "c", "l", self.code)
                    self.assertIn("偏高", msg)
                    self.assertEqual(other.throttle(uid)[0], i + 1)
            self.assertIn("暂停", msg)
            self.assertEqual(other.throttle(uid), (5, 60))
            self.assertEqual(v.throttle(DEFAULT), (0, 0))
            self.assertFalse(v.history(uid))
            clock.return_value = 1059.9
            with self.assertRaisesRegex(ValueError, "1 秒"):
                other.apply(uid, "l", "fast-r", self.code)
            with self.assertRaisesRegex(ValueError, "1 秒"):
                v.attempt(uid, False)
            clock.return_value = 1060
            self.assertEqual(other.throttle(uid), (0, 0))
            self.assertIn("1/5", v.attempt(uid, True))
            with patch("vault.distance", return_value=0.32):
                other.apply(uid, "c", "l", self.code)
            self.assertEqual(v.throttle(uid), (0, 0))
            v.attempt(uid, True)
            v.remove_profile(uid)
            self.assertEqual(other.throttle(uid), (0, 0))

    def test_integrity(self):
        v = self.vault
        uid = v.save_profile("A")
        v.apply(uid, "e", "l", self.code)
        v.apply(DEFAULT, "e", "r", self.code)
        self.assertEqual(v.audit(uid), {"l": "校验通过"})
        self.assertEqual(v.audit(DEFAULT), {"r": "校验通过"})
        self.assertEqual(
            v.inspect_slots(DEFAULT)["r"][1], f"{int(self.code[0].sum())} / 512"
        )
        invalid = self.code.copy()
        invalid[0] = False
        with self.assertRaises(ValueError):
            v.apply(uid, "e", "r", invalid)
        self.assertEqual(v.slots(uid), {"l"})
        legacy = v.legacy("r")
        original = legacy.read_bytes()
        for blob in (original[:10], b"x" * (MAX_BLOB + 1)):
            legacy.write_bytes(blob)
            self.assertEqual(v.audit(DEFAULT)["r"], "异常或不可读")
            with self.assertRaises(ValueError):
                v.apply(DEFAULT, "c", "r", self.code)
            self.assertEqual(legacy.read_bytes(), blob)
        for blob in (
            original,
            vault.protect(b"short", binding(uid, "l")),
            vault.protect(bytes(self.code.size // 8), binding(uid, "l")),
        ):
            with v.db:
                v.db.execute(
                    "UPDATE templates SET sealed=? WHERE profile=?", (blob, uid)
                )
            with self.assertRaises(ValueError):
                v.apply(uid, "l", "l", self.code)
            self.assertEqual(v.audit(uid)["l"], "异常或不可读")
        self.assertEqual(v.throttle(uid), (0, 0))

    def test_privacy(self):
        v = self.vault
        uid = v.save_profile("A")
        v.configure({"history": 1})
        for profile in (uid, DEFAULT):
            v.apply(profile, "e", "l", self.code)
            v.apply(profile, "c", "l", self.code)
            v.attempt(profile, True)
        self.assertEqual(v.history_counts(uid), (1, 2))
        v.disable_and_clear_history()
        self.assertEqual(v.settings()["history"], 0)
        v.record(uid, "c", "l", 0.1)
        self.assertEqual(v.history_counts(DEFAULT), (0, 0))
        for profile in (uid, DEFAULT):
            self.assertEqual(v.audit(profile)["l"], "校验通过")
            self.assertEqual(v.throttle(profile), (1, 0))

    def test_settings(self):
        v = self.vault
        self.assertEqual(v.settings(), DEFAULTS)
        with self.assertRaises(ValueError):
            v.configure({"camera": 999, "history": 1})
        self.assertEqual(v.settings(), DEFAULTS)
        v.configure({"engine": 3, "eye": 1, "camera": 2, "metrics": 0})
        other = Vault(self.root)
        self.addCleanup(other.db.close)
        self.assertEqual(
            other.settings(),
            {"engine": 3, "eye": 1, "camera": 2, "metrics": 0, "history": 0},
        )


if __name__ == "__main__":
    unittest.main()
