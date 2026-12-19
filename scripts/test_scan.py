"""Synthetic tracking and masked fusion regression tests."""

import unittest
from dataclasses import replace

import cv2
import numpy as np
from demo import eye, motion
from iris import distance
from scan import analyze, fuse


def gray(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


class ScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = eye()
        cls.samples = [analyze(gray(motion(cls.base, i))) for i in range(0, 70, 10)]

    def test_off_axis(self):
        canvas = np.full((1080, 1920), 180, np.uint8)
        canvas[100:640, 80:1040] = gray(self.base)
        sample = analyze(canvas)
        self.assertAlmostEqual(sample.x, 560, delta=2)
        self.assertAlmostEqual(sample.y, 370, delta=2)
        self.assertAlmostEqual(sample.radius, 150, delta=2)
        self.assertTrue(0 < sample.score <= 100)
        with self.assertRaises(ValueError):
            analyze(canvas, auto=False)

    def test_rotation_and_outlier(self):
        outlier = replace(analyze(gray(eye(123))), texture=100)
        code, n = fuse([outlier, *self.samples[:6]])
        self.assertEqual(n, 6)
        self.assertLess(distance(self.samples[0].code, code), 0.14)
        self.assertGreater(distance(outlier.code, code), 0.28)

    def test_bad_inputs(self):
        for frame in [
            np.zeros((540, 960), np.uint8),
            cv2.resize(gray(self.base), (320, 180)),
            cv2.GaussianBlur(gray(self.base), (41, 41), 9),
        ]:
            with self.assertRaises(ValueError):
                analyze(frame)
        glare = gray(self.base)
        glare[:, 330:420] = 255
        with self.assertRaises(ValueError):
            analyze(glare)
        with self.assertRaisesRegex(ValueError, "不足"):
            fuse(self.samples[:2])
        with self.assertRaisesRegex(ValueError, "差异"):
            fuse([analyze(gray(eye(i))) for i in range(3)])

    def test_masks(self):
        s = self.samples[0]
        hidden = np.flatnonzero(s.code[0])[:35]
        masked = s.code.copy()
        masked[0, hidden] = False
        masked[1:, hidden] = ~masked[1:, hidden]
        other = replace(s, code=masked)
        code, n = fuse([s, other, replace(other)])
        self.assertFalse(code[:, hidden].any())
        self.assertEqual(distance(code, s.code), 0)
        self.assertEqual(n, 3)


if __name__ == "__main__":
    unittest.main()
