"""Native-resolution eye crops and short-burst template fusion."""

from dataclasses import dataclass

import cv2
import numpy as np
from iris import SIDE, align, extract_gray, require

FRAMES = 30
TOP = 7
MIN_SUPPORT = 3
# A heuristic for stability within one short capture, never a login threshold.
MAX_DRIFT = 0.28


@dataclass
class Sample:
    code: np.ndarray
    x: float
    y: float
    radius: int
    pupil: float
    texture: int
    coverage: int
    exposure: int
    overlay: tuple | None = None

    @property
    def score(self):
        return round(0.45 * self.texture + 0.35 * self.coverage + 0.20 * self.exposure)


def locations(gray):
    """Rank circular dark regions; no digital zoom of the input to the encoder."""
    h, w = gray.shape
    scale = min(1.0, 640 / max(h, w))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sm = cv2.GaussianBlur(small, (5, 5), 1)
    low = np.percentile(sm, 0.5)
    proposals = []
    thresholds = [low + 18, low + 36]
    if low < 5:
        # Digital black borders can consume the whole lower percentile.
        interior = sm[sm > 5]
        if interior.size:
            thresholds.append(np.percentile(interior, 0.5) + 18)
    # A dark border encloses valid features and hides them in RETR_EXTERNAL.
    retrieval = cv2.RETR_LIST if low < 5 else cv2.RETR_EXTERNAL
    for threshold in thresholds:
        mask = (sm < threshold).astype(np.uint8)
        contours, _ = cv2.findContours(mask, retrieval, cv2.CHAIN_APPROX_SIMPLE)
        for shape in contours:
            u, v, a, b = cv2.boundingRect(shape)
            if min(a, b) < max(6, 25 * scale) or not 0.70 < a / b < 1.43:
                continue
            area = cv2.contourArea(shape)
            if not 0.48 < area / (a * b) < 0.92:
                continue
            x, y = (u + a / 2) / scale, (v + b / 2) / scale
            if min(x, y, w - x, h - y) < 86:
                continue
            weight = area / (1 + 4 * ((x / w - 0.5) ** 2 + (y / h - 0.5) ** 2))
            proposals.append((weight, round(x), round(y), round((a + b) / 4 / scale)))
    seen = []
    for _, x, y, r in sorted(proposals, reverse=True):
        if any((x - i) ** 2 + (y - j) ** 2 < 24**2 for i, j in seen):
            continue
        yield x, y, min(300, max(160, 5 * r + 8))
        seen.append((x, y))
        if len(seen) == 3:
            break


def search_regions(gray, auto, previous):
    h, w = gray.shape
    if auto:
        if previous is not None:
            yield previous
        yield from locations(gray)
    # Always try the centre if off-axis candidates failed quality checks.
    yield w // 2, h // 2, 200


def analyze(gray, auto=True, segmenter=None, *, previous=None, raw=None):
    h, w = gray.shape
    if raw is None:
        raw = gray
    if segmenter is not None:
        from segment import extract_ai

        x0, y0 = max(0, (w - 960) // 2), max(0, (h - 720) // 2)
        crop = gray[y0 : h - y0, x0 : w - x0]
        code, info = extract_ai(crop, segmenter)
        return make_sample(raw[y0 : h - y0, x0 : w - x0], x0, y0, code, info)
    reason = None
    checked = set()
    for cx, cy, half in search_regions(gray, auto, previous):
        half = min(half, cx, cy, w - cx, h - cy)
        if half <= 0 or (cx, cy, half) in checked:
            continue
        checked.add((cx, cy, half))
        crop = gray[cy - half : cy + half, cx - half : cx + half]
        try:
            code, info = extract_gray(crop)
        except ValueError as exc:
            reason = reason or str(exc)
            continue
        return make_sample(
            raw[cy - half : cy + half, cx - half : cx + half],
            cx - half,
            cy - half,
            code,
            info,
        )
    raise ValueError(reason or "请将单眼靠近镜头")


def make_sample(crop, x0, y0, code, info):
    x, y = info["center_px"]
    r = info["radius_px"]
    mask = info.get("mask")
    overlay = None
    if mask is not None:
        overlay = (x0, y0, mask)
    yy, xx = np.ogrid[: crop.shape[0], : crop.shape[1]]
    d2 = (xx - x) ** 2 + (yy - y) ** 2
    region = crop[(d2 < r * r) & (d2 > (info["pupil_px"] + 4) ** 2)]
    exposure = np.mean((region >= 30) & (region <= 235))
    return Sample(
        code,
        x0 + x,
        y0 + y,
        r,
        info["pupil_px"],
        round(min(100, info["detail"] * 100 / 16)),
        round(info["usable_columns"] * 100 / int(SIDE.sum())),
        round(exposure * 100),
        overlay,
    )


def fuse(samples):
    """Align against the best consistent reference, then vote only where visible."""
    group = sorted(samples, key=lambda s: s.score, reverse=True)[:TOP]
    require(len(group) >= MIN_SUPPORT, "合格帧不足 3 帧，请重新对焦")
    for anchor in group:
        codes = [anchor.code]
        for other in group:
            if anchor is other:
                continue
            try:
                drift, aligned = align(anchor.code, other.code)
            except ValueError:
                continue
            if drift <= MAX_DRIFT:
                codes.append(aligned)
        if len(codes) > len(group) // 2 and len(codes) >= MIN_SUPPORT:
            break
    else:
        raise ValueError("帧间差异过大，请保持同一只眼稳定")
    stack = np.stack(codes)
    masks = stack[:, 0]
    count = masks.sum(axis=0)
    visible = (count >= MIN_SUPPORT) & (2 * count > len(codes))
    require(visible.sum() >= 150, "稳定可见区域不足，请减少反光和遮挡")
    votes = np.sum(stack[:, 1:] & masks[:, None, :], axis=0)
    # Break ties with the first visible observation at each angle.
    first = stack[masks.argmax(axis=0), 1:, np.arange(count.size)].T
    bits = np.where(2 * votes == count, first, 2 * votes > count)
    return np.vstack([visible, bits & visible]), len(codes)
