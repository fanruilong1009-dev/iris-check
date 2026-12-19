"""Procedural motion tests only. These do not establish presentation attack resistance."""

import unittest

import cv2
import numpy as np
from challenge import PROMPTS, Challenge, Detector
from demo import eye, response
from scan import analyze


def gray(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


class ChallengeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = eye()
        cls.image = gray(base)
        cls.detector = Detector(cls.image, analyze(cls.image))
        cls.frames = {name: gray(response(base, name)) for name in PROMPTS}

    def test_motions_and_reuse(self):
        c = Challenge(0)
        self.assertTrue(set(c.actions) == {"left", "right", "blink"})
        for tick in range(1, 90):
            observed = self.detector.observe(self.frames[c.target])
            self.assertEqual(observed, c.target)
            c.update(observed, 0.08 * tick)
            if c.done:
                break
        self.assertEqual(c.index, 4)
        with self.assertRaisesRegex(ValueError, "结束"):
            c.update("center", tick * 0.08 + 0.08)

    def test_static_and_translated(self):
        for shift in (-26, 0, 24):
            moved = cv2.warpAffine(
                self.image, np.float32([[1, 0, shift], [0, 1, 5]]), (960, 540)
            )
            self.assertIn(self.detector.observe(moved), ("center", "lost"))
        c = Challenge(0)
        with self.assertRaisesRegex(ValueError, "超时"):
            for t in range(1, 65):
                c.update("center", t / 10)
        self.assertFalse(c.done)

    def test_occlusion(self):
        blank = np.zeros_like(self.image)
        self.assertEqual(self.detector.observe(blank), "lost")
        covered = self.image.copy()
        cv2.circle(covered, (480, 270), 110, 185, -1)
        self.assertNotEqual(self.detector.observe(covered), "blink")
        c = Challenge(0)
        with self.assertRaisesRegex(ValueError, "丢失"):
            for i in range(1, 10):
                c.update("lost", 0.1 * i)

    def test_wrong_replay(self):
        c = Challenge(0)
        c.update("center", 0.2)
        c.update("center", 0.4)
        wrong = "left" if c.target != "left" else "right"
        with self.assertRaisesRegex(ValueError, "顺序"):
            for i in range(5, 65):
                c.update(wrong, i / 10)
        self.assertEqual(c.index, 0)

    def test_return_and_drop(self):
        c = Challenge(0)
        for tick in range(1, 9):
            c.update(c.target, 0.1 * tick)
        self.assertEqual(c.phase, "return")
        self.assertEqual(c.index, 0)
        self.assertEqual(c.target, "center")
        with self.assertRaisesRegex(ValueError, "中断"):
            c.update("center", 2.5)


if __name__ == "__main__":
    unittest.main()
