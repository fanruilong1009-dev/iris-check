"""Local regression tests. Uses procedural fixtures only."""

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from demo import eye, motion
from evaluate import evaluate
from segment import Segmenter, extract_ai


class AITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.csv = self.folder / "data.csv"
        self.lines = ["subject,eye,session,role,file"]
        for seed in (1, 2):
            base = eye(seed)
            for index, role in enumerate(("ref", "probe")):
                name = f"{seed}-{role}.png"
                cv2.imwrite(str(self.folder / name), motion(base, index * 3))
                self.lines.append(f"p{seed},left,s{index},{role},{name}")
        self.csv.write_text("\n".join(self.lines))

    def test_protocol(self):
        for engine in ("classic", "ai", "fast"):
            stats = evaluate(self.csv, 0.25, engine)
            self.assertEqual(stats["genuine"]["scored"], 2)
            self.assertEqual(stats["impostor"]["scored"], 2)
            self.assertEqual(stats["genuine"]["errors"], 0)
            self.assertEqual(stats["impostor"]["errors"], 0)
            self.assertFalse(stats["unlock_allowed"])
        for name in self.folder.glob("*.png"):
            cv2.imwrite(
                str(name),
                np.full((320, 400), int(name.name[0]) * 50 + len(name.name), np.uint8),
            )
        result = evaluate(self.csv, 0.25)
        self.assertIsNone(result["impostor"]["fmr"])
        self.assertEqual(result["genuine"]["unscored"], 2)

    def test_integrity(self):
        with self.assertRaisesRegex(ValueError, "校验"):
            Segmenter(self.csv)
        with self.assertRaises(ValueError):
            extract_ai(np.full((480, 640), 100, np.uint8), Segmenter())

    def test_leakage(self):
        self.csv.write_text("\n".join(self.lines).replace("s1", "s0"))
        with self.assertRaisesRegex(ValueError, "跨次"):
            evaluate(self.csv, 0.25)
        self.csv.write_text("\n".join(self.lines).replace("1-probe.png", "1-ref.png"))
        with self.assertRaisesRegex(ValueError, "重复"):
            evaluate(self.csv, 0.25)


if __name__ == "__main__":
    unittest.main()
