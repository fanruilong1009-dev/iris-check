"""Synthetic tracking and masked fusion regression tests."""

import unittest
from dataclasses import replace
from unittest.mock import patch

import cv2
import numpy as np
from demo import eye, motion
from iris import distance
from optics import lighting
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

    def test_lighting(self):
        frame = gray(self.base)
        self.assertIs(lighting(frame, True)[0], frame)
        dim = cv2.convertScaleAbs(frame, alpha=0.36)
        self.assertIs(lighting(dim, False)[0], dim)
        adjusted, gain = lighting(dim, True)
        self.assertTrue(1 < gain <= 1.8)
        s = analyze(adjusted, raw=dim)
        self.assertLess(s.exposure, analyze(adjusted).exposure)
        self.assertLess(distance(s.code, analyze(frame).code), 0.2)
        for level in (10, 240):
            with self.assertRaises(ValueError):
                lighting(np.full_like(frame, level), True)
        noisy = np.clip(
            dim + np.random.default_rng(8).normal(0, 18, dim.shape), 0, 255
        ).astype(np.uint8)
        with self.assertRaisesRegex(ValueError, "噪声"):
            lighting(noisy, True)
        with self.assertRaises(ValueError):
            analyze(lighting(cv2.GaussianBlur(dim, (41, 41), 9), True)[0])

    def test_tracking_and_reacquisition(self):
        frame = gray(self.base)
        with patch(
            "scan.locations", side_effect=AssertionError("unneeded global scan")
        ):
            sample = analyze(frame, previous=(470, 275, 225))
            self.assertAlmostEqual(sample.x, 480, delta=2)
        canvas = np.zeros((1080, 1920), np.uint8)
        canvas[140:680, 850:1810] = frame
        sample = analyze(canvas, previous=(400, 500, 200))
        self.assertAlmostEqual(sample.x, 1330, delta=2)
        with patch("scan.locations", return_value=[(100, 120, 100)]):
            self.assertAlmostEqual(analyze(frame).x, 480, delta=2)
        with self.assertRaises(ValueError):
            analyze(np.zeros_like(frame), previous=(480, 270, 210))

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
