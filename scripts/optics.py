"""Camera negotiation and bounded photometric correction for native-size frames."""

import cv2
import numpy as np


def autofocus(cap):
    """Report the driver setting. It cannot tell us whether the eye is sharp."""
    try:
        if cap.get(cv2.CAP_PROP_AUTOFOCUS) == 1:
            return "自动对焦已开启"
        if cap.set(cv2.CAP_PROP_AUTOFOCUS, 1):
            if cap.get(cv2.CAP_PROP_AUTOFOCUS) == 1:
                return "自动对焦已开启"
            return "已请求自动对焦，未确认"
    except (cv2.error, OSError):
        pass
    return "自动对焦不可用或未知"


def open_camera(index, stop, request_focus=True):
    """Negotiate only at startup. Never drop the first usable frame."""
    for size in ((1920, 1080), (1280, 720), None):
        if stop.is_set():
            break
        cap = None
        keep = False
        try:
            cap = cv2.VideoCapture(index)
            if not cap.isOpened():
                break
            if size:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, size[0])
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, size[1])
            focus = autofocus(cap) if request_focus else "沿用设备对焦设置"
            for _ in range(2):
                if stop.is_set():
                    break
                ok, frame = cap.read()
                if ok and frame is not None and frame.size:
                    keep = True
                    return cap, frame, focus
        except (cv2.error, OSError):
            continue
        finally:
            if cap is not None and not keep:
                cap.release()
    raise OSError("无法启动摄像头，请检查设备、权限和占用情况")


def lighting(gray, enabled):
    """Never upscale. Meter the central field, excluding common black borders."""
    h, w = gray.shape
    roi = gray[h // 6 : h - h // 6, w // 6 : w - w // 6]
    dark, bright = np.percentile(roi[::6, ::6], (10, 90))
    if bright < 45:
        raise ValueError("画面过暗，请增加均匀的环境光")
    if dark > 220:
        raise ValueError("画面过亮，请避开直射光")
    if not enabled or bright >= 90 or bright - dark < 24:
        return gray, 1.0
    # A high residual is usually sensor noise. Avoid amplifying it into texture.
    patch = roi
    if min(patch.shape) > 256:
        y, x = [n // 2 for n in patch.shape]
        patch = patch[y - 128 : y + 128, x - 128 : x + 128]
    residual = cv2.absdiff(patch, cv2.GaussianBlur(patch, (3, 3), 0.9))
    noise = np.median(residual)
    if noise > 5:
        raise ValueError("弱光噪声过多，请增加环境光并稳定镜头")
    gain = min(1.8, 120 / float(bright))
    # Cap gain and preserve the highlight range used by the glare mask.
    x = np.arange(256, dtype=np.float32)
    lut = (
        np.interp(x, [0, 100, 245, 255], [0, 100 * gain, 245, 255])
        .round()
        .astype(np.uint8)
    )
    source = cv2.GaussianBlur(gray, (3, 3), 0.55) if noise >= 2 else gray
    result = cv2.LUT(source, lut)
    if source is not gray:
        result[gray >= 245] = 255
    return result, gain
