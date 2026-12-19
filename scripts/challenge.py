"""Experimental motion challenge. Never an authentication decision."""

import secrets

import cv2
import numpy as np
from iris import require

PROMPTS = {
    "center": "正视镜头，头部保持稳定",
    "left": "←  看向你的左侧",
    "right": "看向你的右侧  →",
    "blink": "轻闭双眼半秒，再睁开",
}


def plan():
    random = secrets.SystemRandom()
    actions = ["left", "right", "blink", random.choice(("left", "right"))]
    random.shuffle(actions)
    return actions


class Detector:
    """Measure pupil motion relative to the surrounding skin, in iris radii."""

    def __init__(self, gray, sample):
        scale = 64 / sample.radius
        self.matrix = np.float32(
            [[scale, 0, 160 - scale * sample.x], [0, scale, 112 - scale * sample.y]]
        )
        self.p = sample.pupil * scale
        ref = self.crop(gray)
        # Use peripheral detail on opposite sides. Never track the moving pupil.
        self.anchors = []
        for x in (18, 254):
            for y in (18, 88, 158):
                patch = ref[y : y + 48, x : x + 48]
                if patch.std() > 5:
                    self.anchors.append((x, y, patch.copy()))
        require(len(self.anchors) >= 2, "眼周纹理不足，请露出更多眼周区域")
        self.reference = self.pupil(ref)
        require(self.reference is not None, "请让瞳孔清晰可见")
        self.dark = float(np.percentile(ref[100:124, 148:172], 30))
        require(self.observe(gray) == "center", "请正视镜头并保持头部稳定")

    def crop(self, gray):
        return cv2.warpAffine(
            gray, self.matrix, (320, 224), borderMode=cv2.BORDER_REPLICATE
        )

    def pupil(self, frame):
        roi = cv2.GaussianBlur(frame[54:170, 64:256], (5, 5), 1)
        low = np.percentile(roi, 2)
        contours, _ = cv2.findContours(
            (roi < low + 21).astype(np.uint8),
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )
        candidates = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if not (
                1.25 * self.p < min(w, h)
                and max(w, h) < 2.8 * self.p
                and 0.66 < w / h < 1.5
            ):
                continue
            if cv2.contourArea(contour) > 0.53 * w * h:
                candidates.append((w * h, x + w / 2 + 64, y + h / 2 + 54))
        if not candidates:
            return None
        return np.array(max(candidates)[1:])

    def observe(self, gray):
        frame = self.crop(gray)
        offsets = []
        for x, y, patch in self.anchors:
            window = frame[y - 16 : y + 64, x - 16 : x + 64]
            _, quality, _, pos = cv2.minMaxLoc(
                cv2.matchTemplate(window, patch, cv2.TM_CCOEFF_NORMED)
            )
            if quality > 0.68:
                offsets.append((pos[0] - 16, pos[1] - 16, x))
        if len({a[2] for a in offsets}) < 2:
            return "lost"
        shifts = np.array(offsets)[:, :2]
        dx, dy = np.median(shifts, axis=0)
        if np.max(np.abs(shifts - [dx, dy])) > 5 or max(abs(dx), abs(dy)) > 13:
            return "lost"
        point = self.pupil(frame)
        if point is None:
            # Closed lid must replace the dark pupil with a horizontal lash line.
            mid = frame[80 + int(dy) : 144 + int(dy), 115 + int(dx) : 205 + int(dx)]
            rows = mid.mean(1)
            if (
                mid.mean() > self.dark + 20
                and np.median(rows) - rows.min() > 20
                and 5 < rows.argmin() < 58
                and np.mean(mid[rows.argmin()] < np.median(rows) - 12) > 0.60
            ):
                return "blink"
            return "lost"
        x, y = point - self.reference - [dx, dy]
        if abs(y) > 14 or abs(x) > 46:
            return "lost"
        if abs(x) <= 6:
            return "center"
        if abs(x) < 13:
            return "moving"
        # Raw camera is unmirrored. User's left appears on image right.
        return "left" if x > 0 else "right"


class Challenge:
    """Require a prompted action and return to center, with monotonic deadlines."""

    def __init__(self, now):
        self.actions = plan()
        self.index = 0
        self.target = "center"
        self.start = self.last = self.changed = now
        self.since = None
        self.lost = None
        self.wrong_since = None
        self.phase = "baseline"
        self.done = False

    def check_time(self, now):
        require(not self.done, "本轮已结束")
        require(self.last <= now and now - self.last < 1.2, "画面中断，动作测试取消")
        require(now - self.start < 30 and now - self.changed < 5, "动作超时，请重试")

    def update(self, observed, now):
        self.check_time(now)
        self.last = now
        if observed == "lost":
            if self.lost is None:
                self.lost = now
            require(now - self.lost < 0.65, "跟踪丢失，请保持头部稳定")
        else:
            self.lost = None
        if (
            self.phase == "action"
            and observed in {"left", "right", "blink"}
            and observed != self.target
        ):
            if self.wrong_since is None:
                self.wrong_since = now
            require(now - self.wrong_since < 0.35, "动作顺序不符，请重试")
        else:
            self.wrong_since = None
        if observed != self.target or now - self.changed < 0.12:
            self.since = None
            return
        if self.since is None:
            self.since = now
            return
        if now - self.since < 0.14:
            return
        self.since = None
        self.changed = now
        if self.phase == "action":
            self.target = "center"
            self.phase = "return"
        else:
            if self.phase == "return":
                self.index += 1
            if self.index == len(self.actions):
                self.done = True
                return
            self.phase = "action"
            self.target = self.actions[self.index]
