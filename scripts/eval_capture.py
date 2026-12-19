"""Paired classic-camera quality tests with reproducible synthetic input only."""

import json

import cv2
import numpy as np
from demo import eye, motion
from optics import lighting
from scan import analyze


def measure():
    cases = ("normal", "dim", "dim_noisy", "dim_blurred", "very_dark")
    totals = {name: {"frames": 0, "off": 0, "auto": 0} for name in cases}
    rng = np.random.default_rng(8)
    for seed in (7, 31, 42):
        base = eye(seed)
        for step in (0, 9, 18, 27):
            frame = motion(base, step)
            dim = cv2.convertScaleAbs(frame, alpha=0.36)
            noise = rng.normal(0, 18, dim.shape[:2])
            noisy = np.clip(dim.astype(float) + noise[:, :, None], 0, 255).astype(
                np.uint8
            )
            frames = (
                frame,
                dim,
                noisy,
                cv2.GaussianBlur(dim, (41, 41), 9),
                cv2.convertScaleAbs(frame, alpha=0.12),
            )
            for name, fixture in zip(cases, frames, strict=True):
                totals[name]["frames"] += 1
                gray = cv2.cvtColor(fixture, cv2.COLOR_BGR2GRAY)
                for enabled, key in ((False, "off"), (True, "auto")):
                    try:
                        corrected, _ = lighting(gray, enabled)
                        analyze(corrected, raw=gray)
                    except ValueError:
                        continue
                    totals[name][key] += 1
    return totals


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
