import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps
from scipy import ndimage as nd

ANGLES = np.arange(512) * (2 * np.pi / 512)
C, S = np.cos(ANGLES), np.sin(ANGLES)
SIDE = abs(C) > 0.65


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_gray(path):
    with Image.open(path, formats=["PNG", "JPEG"]) as im:
        require(im.width * im.height <= 12000000 and im.n_frames == 1, "图片过大或多帧")
        im = ImageOps.exif_transpose(im).convert("L")
        im.thumbnail((800, 600))
        return np.asarray(im, dtype=np.uint8)


def extract(path, engine="classic"):
    a = read_gray(path)
    if engine in ("ai", "fast"):
        from segment import Segmenter, extract_ai

        code, info = extract_ai(a, Segmenter(fast=engine == "fast"))
        info.pop("mask")
        return code, info
    return extract_gray(a)


def extract_gray(a):
    a = np.asarray(a, dtype=np.float32)
    h, w = a.shape
    require(min(h, w) >= 160, "分辨率不足")
    smooth = nd.gaussian_filter(a, 1.5)
    low = np.percentile(smooth, 1)
    labels, _ = nd.label(nd.binary_closing(smooth < low + 18, iterations=2))
    candidates = []
    for i, (ys, xs) in enumerate(nd.find_objects(labels), 1):
        dx, dy = xs.stop - xs.start, ys.stop - ys.start
        x, y = xs.start + dx / 2, ys.start + dy / 2
        if min(dx, dy) < 24 or not 0.75 < dx / dy < 1.33:
            continue
        if abs(x - w / 2) > 0.2 * w or abs(y - h / 2) > 0.2 * h:
            continue
        fill = np.mean(labels[ys, xs] == i)
        if 0.58 < fill < 0.91:
            candidates.append((dx * dy, x, y, (dx + dy) / 4))
    require(candidates, "瞳孔边界不清，请正视镜头并重新对焦")
    _, x, y, p = max(candidates)

    def sample(img, radii):
        return nd.map_coordinates(
            img, [y + radii * S, x + radii * C], order=1, mode="nearest"
        )

    radii = np.arange(max(80, int(1.65 * p)), int(min(x, w - x, y, h - y, 5 * p)) - 5)
    require(len(radii) > 5, "虹膜过小或边缘被裁切")
    edges = sample(smooth, radii[:, None] + 4) - sample(smooth, radii[:, None] - 4)
    strength = np.median(edges[:, SIDE], axis=1)
    k = strength.argmax()
    r = int(radii[k])
    require(
        strength[k] > 14
        and all(np.median(edges[k, m]) > 10 for m in (C > 0.7, C < -0.7)),
        "虹膜外缘不明确",
    )
    strip = sample(a, np.linspace(p + 5, r - 6, 48)[:, None])
    valid = SIDE & (edges[k] > 7) & (strip.min(0) > low + 8) & (strip.max(0) < 245)
    return encode(strip, valid, x, y, p, r)


def encode(strip, valid, x, y, p, r):
    valid = nd.minimum_filter1d(valid, 9, mode="wrap")
    require(valid.sum() >= 150, "遮挡或反光过多")
    detail = strip - nd.gaussian_filter1d(strip, 4, axis=1, mode="wrap")
    contrast = float(detail[:, valid].std())
    require(contrast >= 4, "纹理不足或失焦")
    freq = np.fft.fftfreq(512)
    spectrum = np.fft.fft(detail, axis=1)
    bits = []
    for center in (0.065, 0.135):
        wave = np.fft.ifft(
            spectrum
            * np.exp(-0.5 * ((freq - center) / (0.38 * center)) ** 2)
            * (freq > 0)
        )
        bits.extend([wave.real > 0, wave.imag > 0])
    return np.vstack([valid, *bits]), {
        "center_px": (x, y),
        "pupil_px": p,
        "radius_px": r,
        "usable_columns": int(valid.sum()),
        "detail": round(contrast, 2),
    }


def align(a, b):
    scores = []
    for shift in range(-16, 17):
        rotated = np.roll(b, shift, axis=1)
        mask = a[0] & rotated[0]
        if mask.sum() >= 128:
            scores.append(
                (float(np.mean(a[1:, mask] != rotated[1:, mask])), abs(shift), shift)
            )
    require(scores, "共同有效区域不足")
    score, _, shift = min(scores)
    return score, np.roll(b, shift, axis=1)


def distance(a, b):
    return align(a, b)[0]


# Consistency between repeated acquisitions, never a login threshold.
ROUND_DRIFT = 0.28


def combine_rounds(codes):
    """Align three independently fused rounds and retain only shared columns."""
    require(len(codes) == 3, "三轮录入需要三个样本")
    first, second, third = codes
    d12, b = align(first, second)
    d13, c = align(first, third)
    d23 = distance(second, third)
    worst = max(d12, d13, d23)
    require(worst <= ROUND_DRIFT, "三轮纹理差异过大，请确认同一只眼后重新录入")
    visible = first[0] & b[0] & c[0]
    require(visible.sum() >= 150, "三轮共同可见区域不足，请减少遮挡并重试")
    bits = np.stack([code[1:, visible] for code in (first, b, c)])
    for i, j in ((0, 1), (0, 2), (1, 2)):
        require(
            np.mean(bits[i] != bits[j]) <= ROUND_DRIFT,
            "三轮对齐后纹理不稳定，请重新录入",
        )
    merged = np.zeros_like(first)
    merged[0] = visible
    merged[1:, visible] = bits.sum(axis=0) >= 2
    return merged, worst


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["quality", "enroll", "compare"])
    parser.add_argument("photo")
    parser.add_argument("--eye", choices=["left", "right"])
    parser.add_argument("--vault", type=Path)
    parser.add_argument(
        "--engine", choices=["classic", "ai", "fast"], default="classic"
    )
    args = parser.parse_args()
    code, info = extract(args.photo, args.engine)
    info["engine"] = args.engine
    if args.action == "quality":
        return info
    path = args.vault
    require(path and args.eye, "请指定 --vault 和 --eye")
    key = bytes.fromhex(os.environ.pop("IRIS_KEY", ""))
    require(len(key) == 32, "需要独立的 32 字节 IRIS_KEY")
    cipher = AESGCM(key)
    prefix = {"classic": "iris-v1/", "ai": "iris-ai-v1/", "fast": "iris-fast-v1/"}[
        args.engine
    ]
    aad = (prefix + args.eye).encode()
    if args.action == "enroll":
        nonce = os.urandom(12)
        blob = nonce + cipher.encrypt(nonce, np.packbits(code).tobytes(), aad)
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as f:
            f.write(blob)
        return dict(info, enrolled=True)
    with path.open("rb") as f:
        blob = f.read(code.size // 8 + 29)
    require(len(blob) == code.size // 8 + 28, "模板长度错误")
    raw = cipher.decrypt(blob[:12], blob[12:], aad)
    ref = np.unpackbits(np.frombuffer(raw, np.uint8)).astype(bool).reshape(code.shape)
    return dict(info, hamming_distance=round(distance(ref, code), 6))


if __name__ == "__main__":
    try:
        print(json.dumps(dict(run(), unlock_allowed=False)))
    except (
        OSError,
        ValueError,
        InvalidTag,
        ImportError,
        RuntimeError,
        Image.DecompressionBombError,
        SyntaxError,
    ) as exc:
        msg = (
            str(exc)
            if type(exc) == ValueError
            else "读取、创建或认证失败，请检查文件、密钥与眼别"
        )
        print(json.dumps({"error": msg, "unlock_allowed": False}, ensure_ascii=False))
        sys.exit(1)
