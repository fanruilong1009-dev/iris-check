"""Procedural eye for offline UI tests. No photographs or sensor access."""

import cv2
import numpy as np


def eye(seed=42):
    rng = np.random.default_rng(seed)
    y, x = np.indices((540, 960), dtype=np.float32)
    x, y = x - 480, y - 270
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    noise = rng.normal(0, 1, x.shape).astype(np.float32)
    field = rng.normal(0, 1, (64, 1024)).astype(np.float32)
    fibers = cv2.remap(
        field,
        (theta + np.pi) * 162 + 2 * np.sin(r / 17),
        r / 9,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_WRAP,
    )
    grain = cv2.GaussianBlur(noise, (7, 7), 1)
    texture = 120 + 17 * fibers + 24 * grain + 10 * np.sin(r / 12 + np.sin(13 * theta))
    iris = np.clip(texture - 25 * (r / 150) ** 5, 60, 182)
    base = 212 - 45 * (x / 375) ** 2 - 14 * (y / 180) ** 2 + grain * 6
    img = np.where(r < 150, iris, base)
    img = np.where(r < 51, 19 + 3 * grain, img)
    lid = y + 170 * (1 - (x / 382) ** 2)
    lower = 157 * (1 - (x / 382) ** 2) - y
    skin = 93 + 27 * np.cos(y / 56) + grain * 8 + noise * 3
    img = np.where(np.minimum(lid, lower) < 0, skin, img)
    img -= 32 * np.exp(-((lid / 8) ** 2)) + 17 * np.exp(-(((lid + 46) / 8) ** 2))
    img += 210 * np.exp(-((x - 18) ** 2 + (y + 21) ** 2) / 95)
    rgb = np.repeat(img[:, :, None], 3, axis=2)
    rgb[(r < 150) & (r > 51)] *= np.array([1.18, 1.08, 0.68])
    return rgb.clip(0, 255).astype(np.uint8)


def motion(base, i):
    h, w = base.shape[:2]
    mat = cv2.getRotationMatrix2D((w / 2, h / 2), 3 * np.sin(i / 14), 1)
    mat[:, 2] += [w * 0.12 * np.sin(i / 28), 8 * np.cos(i / 10)]
    return cv2.warpAffine(base, mat, (w, h), borderMode=cv2.BORDER_REFLECT)


def response(base, action):
    """Generate synthetic challenge frames without changing the detector."""
    if action == "center":
        return base
    frame = base.copy()
    if action == "blink":
        cv2.ellipse(frame, (480, 270), (204, 168), 0, 0, 360, (109, 126, 146), -1)
        cv2.line(frame, (280, 270), (680, 270), (26, 30, 38), 12)
    elif action in ("left", "right"):
        dx = 54 if action == "left" else -54
        cv2.circle(frame, (480, 270), 151, (204, 204, 204), -1)
        iris = base[120:421, 330:631]
        mask = cv2.circle(np.zeros((301, 301), np.uint8), (150, 150), 150, 255, -1)
        cv2.copyTo(iris, mask, frame[120:421, 330 + dx : 631 + dx])
    return frame
