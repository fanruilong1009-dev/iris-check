"""Local ONNX inference on a single eye. No image download or upload."""

import hashlib
from pathlib import Path

import cv2
import numpy as np
from iris import SIDE, C, S, encode, require

MODEL = Path(__file__).resolve().parents[1] / "models" / "iris.onnx"
SHA256 = "3cc14fc21bb019eb3f1a70db961e35ad8f7f1513e5016b89959aae5ea9b3198d"


class Segmenter:
    def __init__(self, path=MODEL, *, fast=False):
        self.size = (416, 320) if fast else (640, 480)
        import onnxruntime as ort

        ort.disable_telemetry_events()
        data = path.read_bytes()
        require(
            hashlib.sha256(data).hexdigest() == SHA256,
            "模型校验失败，请重新获取原始模型",
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            data, sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.name = self.session.get_inputs()[0].name

    def predict(self, gray):
        require(gray.ndim == 2 and gray.dtype == np.uint8, "需要 8 位灰度图")
        x = cv2.resize(gray, self.size).astype(np.float32) / 255
        means = np.array([0.485, 0.456, 0.406], np.float32)[:, None, None]
        std = np.array([0.229, 0.224, 0.225], np.float32)[:, None, None]
        try:
            prob = self.session.run(None, {self.name: ((x - means) / std)[None]})[0][0]
        except Exception as exc:
            raise RuntimeError("ONNX 推理失败") from exc
        require(
            prob.shape == (4, *self.size[::-1]) and np.isfinite(prob).all(),
            "模型输出异常",
        )
        eye, iris, pupil, lashes = [
            cv2.resize(ch, gray.shape[::-1], interpolation=cv2.INTER_NEAREST) > 0.5
            for ch in prob
        ]
        return eye & iris & ~pupil, pupil, lashes


def circle(mask):
    parts, _ = cv2.findContours(
        mask.astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    require(parts, "未找到眼部边界，请将一只眼睛置于中央")
    contour = max(parts, key=cv2.contourArea)
    (x, y), r = cv2.minEnclosingCircle(contour)
    require(cv2.contourArea(contour) > 0.48 * np.pi * r * r, "边界不完整，请正视镜头")
    return x, y, r


def extract_ai(gray, segmenter):
    visible, pupil, lashes = segmenter.predict(gray)
    x, y, r = circle(visible | pupil)
    u, v, p = circle(pupil)
    h, w = gray.shape
    require(r >= 80, "虹膜直径不足 160 像素，请靠近镜头")
    require(
        0.15 * r <= p <= 0.68 * r and np.hypot(x - u, y - v) < 0.3 * r,
        "请正视镜头并保持单眼居中",
    )
    require(min(x, w - x, y, h - y) > 0.90 * r, "虹膜边缘被裁切")
    safe = visible & ~lashes & (gray > 8) & (gray < 245)
    # Map between independent inner/outer centers, preserving native resolution.
    xx = np.linspace(u + (p + 4) * C, x + (r - 5) * C, 48, dtype=np.float32)
    yy = np.linspace(v + (p + 4) * S, y + (r - 5) * S, 48, dtype=np.float32)
    mask = cv2.remap(safe.astype(np.uint8), xx, yy, cv2.INTER_NEAREST).astype(bool)
    strip = cv2.remap(gray.astype(np.float32), xx, yy, cv2.INTER_LINEAR)
    valid = SIDE & (mask.mean(0) >= 0.90)
    # Use only supported pixels to fill short gaps before angular filtering.
    clean = np.where(mask, strip, 0)
    counts = mask.sum(0)
    means = clean.sum(0) / np.maximum(1, counts)
    strip = np.where(mask, strip, means[None, :]).astype(np.float32)
    code, info = encode(strip, valid, x, y, p, round(r))
    info["pupil_center"] = (u, v)
    info["mask"] = safe
    return code, info
