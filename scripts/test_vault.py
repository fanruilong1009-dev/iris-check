"""Only temporary, procedural test data. Windows runs the actual DPAPI adapter."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from demo import eye
from scan import analyze
from vault import DEFAULT, DEFAULTS, HISTORY_LIMIT, Vault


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
