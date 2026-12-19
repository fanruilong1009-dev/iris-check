"""Small, fixed, visible-light sanity check. Never extracts or matches codes."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image, ImageOps
from segment import SHA256, Segmenter

# Approximate ellipses and visible eyelid boundaries marked on a 400 x 300 grid.
# (outer ellipse, pupil ellipse, optional clipping polygon). Glints included.
LABELS = {
    0: (
        (182, 145, 70, 89),
        (189, 146, 37, 50),
        [
            (90, 106),
            (140, 65),
            (190, 46),
            (280, 74),
            (280, 240),
            (184, 231),
            (130, 215),
            (90, 190),
        ],
    ),
    1: ((197, 158, 46, 49), (200, 158, 12, 12), None),
    2: (
        (161, 128, 79, 85),
        (158, 123, 24, 27),
        [
            (65, 90),
            (116, 62),
            (155, 58),
            (193, 64),
            (254, 99),
            (254, 179),
            (198, 204),
            (140, 220),
            (65, 200),
        ],
    ),
    3: ((202, 143, 81, 60), (206, 141, 21, 17), None),
    5: (
        (191, 142, 72, 90),
        (195, 137, 19, 24),
        [
            (100, 110),
            (143, 78),
            (185, 62),
            (224, 59),
            (280, 70),
            (280, 254),
            (100, 254),
        ],
    ),
    7: (
        (193, 152, 187, 135),
        (189, 152, 60, 46),
        [
            (0, 117),
            (55, 58),
            (134, 29),
            (203, 20),
            (291, 30),
            (398, 60),
            (398, 300),
            (0, 300),
        ],
    ),
    8: (
        (203, 143, 79, 84),
        (208, 137, 27, 27),
        [(109, 99), (156, 73), (195, 66), (241, 70), (289, 97), (289, 238), (109, 238)],
    ),
}


def reference(index):
    outer, pupil, polygon = LABELS[index]
    mask = np.zeros((300, 400), np.uint8)
    for ellipse, value in [(outer, 1), (pupil, 0)]:
        cv2.ellipse(mask, ellipse[:2], ellipse[2:], 0, 0, 360, value, -1)
    if polygon:
        mask &= cv2.fillPoly(np.zeros_like(mask), [np.array(polygon, np.int32)], 1)
    return mask.astype(bool)


def main(folder, fast=False):
    manifest = Path(__file__).resolve().parents[1] / "docs" / "visible.json"
    expected = {
        r["index"]: r["sha256"] for r in json.loads(manifest.read_text())["images"]
    }
    model = Segmenter(fast=fast)
    model.predict(np.zeros((480, 640), np.uint8))
    rows = []
    for i in LABELS:
        path = folder / f"{i}.jpg"
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected[i]:
            raise ValueError(f"{i}.jpg 与参考标注不对应，请核对版本")
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("L")
            im.thumbnail((960, 720))
            gray = np.array(im)
        start = perf_counter()
        iris, _, _ = model.predict(gray)
        ms = (perf_counter() - start) * 1000
        pred = cv2.resize(
            iris.astype("uint8"), (400, 300), interpolation=cv2.INTER_NEAREST
        ).astype(bool)
        ref = reference(i)
        overlap = int((pred & ref).sum())
        rows.append(
            {
                "index": i,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "iou": round(overlap / (pred | ref).sum(), 4),
                "dice": round(2 * overlap / (pred.sum() + ref.sum()), 4),
                "ms": round(ms, 1),
            }
        )
    print(
        json.dumps(
            {
                "resolution": model.size,
                "model_sha256": SHA256,
                "images": rows,
                "mean_iou": round(np.mean([r["iou"] for r in rows]), 4),
                "mean_dice": round(np.mean([r["dice"] for r in rows]), 4),
                "median_ms": float(np.median([r["ms"] for r in rows])),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fast", action="store_true")
    args = parser.parse_args()
    main(args.folder, args.fast)
