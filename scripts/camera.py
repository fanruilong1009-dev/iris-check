"""Windows camera desktop and an isolated synthetic demo."""

import argparse
import sqlite3
import sys
import time
from collections import deque
from queue import Empty, Queue
from threading import Event, Thread

import cv2
import numpy as np
from challenge import PROMPTS, Challenge, Detector
from iris import ROUND_DRIFT, combine_rounds, distance, require
from optics import lighting, open_camera
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from scan import FRAMES, MAX_DRIFT, MIN_SUPPORT, TOP, analyze, fuse
from vault import DEFAULT, DEFAULTS, ENGINES, Vault

BENCH_FRAMES = 30
MODEL_ERROR = "模型不可用，请检查文件和依赖或切回经典模式"


def benchmark_summary(rows, demo, engine, size, focus, compensate, dim):
    elapsed = rows[-1][0] - rows[0][0]
    fps = (len(rows) - 1) / elapsed if elapsed > 0 else 0
    median, p95 = np.percentile([r[1] for r in rows], [50, 95])
    good = sum(r[2] for r in rows)
    source = ("合成演示（暗）" if dim else "合成演示") if demo else "摄像头"
    boosted = sum(r[3] > 1 for r in rows)
    correction = f"弱光补偿 {boosted} 帧" if compensate else "弱光补偿已关闭"
    name = ("经典自动", "经典手动", "AI 标准", "AI 快速")[engine]
    return (
        f"{source} · {name} · {size[0]}×{size[1]} · 质检 {good}/{len(rows)}\n"
        f"预览 {fps:.1f} FPS · 中位数 {median:.0f} ms · P95 {p95:.0f} ms\n"
        f"{focus} · {correction}"
    )


STYLE = """
QWidget {background:#0b111b;color:#e7eef9;font-size:14px}
QFrame#panel {background:#121d2c;border:1px solid #223149;border-radius:15px}
QLabel {background:transparent}
QLabel#muted {color:#9bafc6;font-size:13px}
QLabel#accent {color:#66e2c1;font-weight:600}
QLabel#title {font-size:24px;font-weight:700}
QLabel#score {font-size:37px;color:#66e2c1;font-weight:700}
QLabel#feed {background:#070c14;border-radius:8px;color:#93abc7}
QPushButton,QComboBox {background:#1c2b40;border:1px solid #2d4059;
    border-radius:8px;padding:9px 14px;font-weight:600}
QPushButton:hover {background:#293f57}
QPushButton:checked {color:#83f3d7;border:1px solid #4bcbae;background:#163937}
QPushButton#primary {background:#69e3c0;color:#082921}
QPushButton#primary:hover {background:#99f6db}
QPushButton:disabled,QPushButton#primary:disabled,QComboBox:disabled {color:#8193ad;background:#1a2536}
QProgressBar {border:0;background:#29384d;border-radius:3px}
QProgressBar::chunk {background:#61dbbb;border-radius:3px}
"""


def process(mode, eye, code):
    vault = Vault.local()
    try:
        return vault.apply(DEFAULT, mode, eye, code)
    finally:
        vault.db.close()


def preview(frame, sample, auto):
    h, w = frame.shape[:2]
    scale = min(960 / w, 540 / h)
    view = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if sample and sample.overlay is not None:
        left, top, mask = sample.overlay
        x, y = round(left * scale), round(top * scale)
        roi = view[
            y : round((top + mask.shape[0]) * scale),
            x : round((left + mask.shape[1]) * scale),
        ]
        active = cv2.resize(
            mask.astype(np.uint8), roi.shape[1::-1], interpolation=cv2.INTER_NEAREST
        )
        roi[active > 0] = roi[active > 0] * 0.70 + np.array([190, 245, 80]) * 0.30
        contours, _ = cv2.findContours(active, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(roi, contours, -1, (195, 235, 106), 1, cv2.LINE_AA)
    elif sample:
        center = round(sample.x * scale), round(sample.y * scale)
        for r in (sample.radius, sample.pupil):
            cv2.circle(view, center, round(r * scale), (195, 235, 106), 2, cv2.LINE_AA)
    elif not auto:
        cv2.circle(
            view,
            (view.shape[1] // 2, view.shape[0] // 2),
            round(80 * scale),
            (88, 201, 255),
            2,
        )
    return cv2.flip(view, 1)


def stream(demo, index, stop, config, out, request_focus=True):
    cap = None
    model = None
    model_index = None
    focus = "无实体设备"
    previous = None
    previous_key = None
    try:
        if demo:
            from demo import eye, motion, response

            base = eye()
        else:
            try:
                cap, first, focus = open_camera(index, stop, request_focus)
            except OSError as exc:
                out.put(str(exc))
                return
        i = 0
        while not stop.is_set():
            if out.full():
                stop.wait(0.008)
                continue
            started = time.monotonic()
            generation, tracking, action, compensate, dim = config[0]
            ai = tracking >= 2
            if demo:
                frame = response(base, action) if action else motion(base, i)
                if dim:
                    frame = cv2.convertScaleAbs(frame, alpha=0.36)
            elif i == 0:
                frame = first
                first = None
            else:
                ok, frame = cap.read()
                if not ok or frame is None or not frame.size:
                    out.put("无法读取画面，请检查摄像头权限和占用情况")
                    return
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            key = (generation, gray.shape)
            if key != previous_key:
                previous = None
                previous_key = key
            if action in PROMPTS:
                out.put(
                    (
                        generation,
                        preview(frame, None, True),
                        None,
                        "",
                        gray,
                        None,
                        frame.shape[1::-1],
                        focus,
                        1.0,
                    )
                )
                i += 1
                stop.wait(0.06)
                continue
            gain = 1.0
            try:
                if ai and model_index != tracking:
                    from segment import Segmenter

                    try:
                        model = Segmenter(fast=tracking == 3)
                        model_index = tracking
                    except (OSError, ValueError, ImportError, RuntimeError) as exc:
                        raise ValueError(MODEL_ERROR) from exc
                adjusted, gain = lighting(gray, compensate)
                sample = analyze(
                    adjusted,
                    tracking == 0,
                    model if ai else None,
                    previous=previous,
                    raw=gray,
                )
                if tracking == 0:
                    previous = (
                        round(sample.x),
                        round(sample.y),
                        max(160, round(sample.radius * 1.5)),
                    )
                hint = (
                    "绿色为 AI 可用区域，请保持单眼居中"
                    if ai
                    else "已定位虹膜边界，请保持稳定"
                )
            except ValueError as exc:
                previous = None
                sample = None
                hint = str(exc)
            out.put(
                (
                    generation,
                    preview(frame, sample, tracking == 0),
                    sample,
                    hint,
                    gray if action == "anchor" else None,
                    (time.monotonic() - started) * 1000,
                    frame.shape[1::-1],
                    focus,
                    gain,
                )
            )
            i += 1
            stop.wait(max(0, 0.08 - (time.monotonic() - started)))
    except (cv2.error, OSError, RuntimeError, ImportError, ValueError) as exc:
        out.put("采集异常，请检查设备 · " + type(exc).__name__)
    finally:
        if cap is not None:
            cap.release()


def label(text, style=""):
    item = QLabel(text)
    item.setObjectName(style)
    return item


def bar():
    item = QProgressBar()
    item.setTextVisible(False)
    item.setFixedHeight(6)
    item.setValue(0)
    return item


def panel():
    box = QFrame()
    box.setObjectName("panel")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 18, 18, 18)
    layout.setSpacing(12)
    return box, layout


class Window(QWidget):
    def __init__(
        self,
        demo=False,
        index=0,
        vault=None,
        uid=DEFAULT,
        settings=None,
        request_focus=True,
    ):
        super().__init__()
        self.demo = demo
        self.vault = vault
        self.uid = uid
        self.owns_vault = not demo and vault is None
        if self.owns_vault:
            self.vault = Vault.local()
        profile = "" if demo else self.vault.profiles()[uid]
        self.prefs = DEFAULTS if settings is None else settings
        self.times = deque(maxlen=20)
        self.benchmark_rows = []
        self.refs = {}
        self.rounds = []
        self.round_expiry = None
        self.mode = None
        self.ready = False
        self.samples = []
        self.count = 0
        self.index = index
        self.request_focus = request_focus
        self.config = [(0, self.prefs["engine"], None, True, False)]
        self.challenge = None
        self.detector = None
        self.anchor = None
        self.deadline = None
        self.frames = FRAMES
        self.setWindowTitle("Iris Check  •  v1.0 RC1")
        self.setStyleSheet(STYLE)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("Iris Check", "title"))
        top.addWidget(label("   /   虹膜采集实验室     v1.0 RC1", "muted"))
        top.addStretch()
        self.focus_status = label("等待设备", "muted")
        self.focus_status.setVisible(not demo)
        self.focus_status.setToolTip(
            "显示驱动报告的状态。请根据画面清晰度判断实际对焦效果。"
        )
        top.addWidget(self.focus_status)
        self.dim = QPushButton("模拟弱光")
        self.dim.setCheckable(True)
        self.dim.setVisible(demo)
        self.dim.clicked.connect(self.change)
        top.addWidget(self.dim)
        self.light = QPushButton("弱光补偿 · 自动")
        self.light.setCheckable(True)
        self.light.setChecked(True)
        self.light.setToolTip(
            "仅对较暗的画面做有限增益。预览和曝光指标始终使用原始亮度。"
        )
        self.light.clicked.connect(self.change)
        top.addWidget(self.light)
        top.addSpacing(10)
        top.addWidget(
            label(
                "●   合成演示   ·   仅内存"
                if demo
                else f"●   {profile}   ·   本地处理",
                "accent",
            )
        )
        root.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body)
        left, col = panel()
        body.addWidget(left)
        header = QHBoxLayout()
        header.addWidget(label("镜像预览"))
        header.addStretch()
        self.telemetry = label("等待画面", "muted")
        self.telemetry.setVisible(bool(self.prefs["metrics"]))
        header.addWidget(self.telemetry)
        header.addSpacing(8)
        self.tracking = QComboBox()
        self.tracking.addItems(ENGINES)
        self.tracking.setCurrentIndex(self.prefs["engine"])
        self.frames = TOP if self.prefs["engine"] >= 2 else FRAMES
        header.addWidget(self.tracking)
        col.addLayout(header)
        self.feed = label("正在准备画面…", "feed")
        self.feed.setFixedSize(608, 342)
        col.setSpacing(10)
        self.feed.setAlignment(Qt.AlignCenter)
        col.addWidget(self.feed)
        self.hint = label("请将一只眼睛靠近镜头", "accent")
        col.addWidget(self.hint)
        right, side = panel()
        body.addWidget(right)
        right.setFixedWidth(290)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget {background:transparent}")
        side.addWidget(self.stack)
        quality = QWidget()
        quality.setStyleSheet("background:transparent")
        metrics = QVBoxLayout(quality)
        metrics.setContentsMargins(0, 0, 0, 0)
        metrics.setSpacing(12)
        self.stack.addWidget(quality)
        guide = QWidget()
        guide.setStyleSheet("background:transparent")
        steps = QVBoxLayout(guide)
        steps.setContentsMargins(0, 0, 0, 0)
        self.counter = label("动作挑战", "muted")
        steps.addWidget(self.counter)
        self.gesture = label("", "score")
        self.gesture.setAlignment(Qt.AlignCenter)
        self.instruction = label("", "accent")
        self.instruction.setAlignment(Qt.AlignCenter)
        steps.addStretch()
        steps.addWidget(self.gesture)
        steps.addWidget(self.instruction)
        steps.addStretch()
        self.stepbars = [bar() for _ in range(4)]
        stages = QHBoxLayout()
        for item in self.stepbars:
            stages.addWidget(item)
        steps.addLayout(stages)
        steps.addWidget(label("每步完成后回正，等待下一条指令。", "muted"))
        self.stack.addWidget(guide)
        metrics.addWidget(label("画面质量  /  100"))
        self.score = label("—", "score")
        metrics.addWidget(self.score)
        self.gauges = []
        for text in ("纹理清晰度", "有效区域", "曝光适宜度"):
            row = QHBoxLayout()
            row.addWidget(label(text, "muted"))
            row.addStretch()
            val = label("—")
            row.addWidget(val)
            metrics.addLayout(row)
            gauge = bar()
            metrics.addWidget(gauge)
            self.gauges.append((val, gauge))
        metrics.addStretch()
        self.diameter = label("虹膜直径   —", "muted")
        metrics.addWidget(self.diameter)
        metrics.addWidget(label("质量分仅用于选帧，不能验证身份。", "muted"))
        metrics.addSpacing(4)
        eyes = QHBoxLayout()
        self.group = QButtonGroup(self)
        for i, name in enumerate(["本人左眼", "本人右眼"]):
            btn = QPushButton(name)
            btn.setCheckable(True)
            self.group.addButton(btn, i)
            btn.setChecked(i == self.prefs["eye"])
            eyes.addWidget(btn)
        side.addLayout(eyes)
        actions = QHBoxLayout()
        self.result = label("请先录入，再用同一只眼比对")
        self.result.setWordWrap(True)
        actions.addWidget(self.result, 1)
        self.copy_result = QPushButton("复制报告")
        self.copy_result.setToolTip("复制本次评测文字，不包含画面、模板或用户信息")
        self.copy_result.clicked.connect(
            lambda: QApplication.clipboard().setText(self.result.text())
        )
        self.copy_result.hide()
        actions.addWidget(self.copy_result)
        self.bench = QPushButton("设备评测   B")
        self.bench.setShortcut("B")
        self.bench.setToolTip("统计 30 帧预览性能和质检结果，无需录入，不保存画面")
        self.bench.clicked.connect(lambda: self.start("b"))
        self.enroll = QPushButton("录入   E")
        self.enroll.setObjectName("primary")
        self.compare = QPushButton("比对   C")
        self.live = QPushButton("动作比对   L")
        self.live.setShortcut("L")
        self.live.setToolTip(
            "先录入同一眼的模板。四步动作仅用于实验，不能证明真人在场。"
        )
        self.live.clicked.connect(lambda: self.start("l"))
        self.retry = QPushButton("重新连接")
        self.retry.setObjectName("primary")
        self.retry.clicked.connect(self.reconnect)
        self.retry.hide()
        actions.addWidget(self.retry)
        self.cancel = QPushButton("取消")
        for btn in (self.bench, self.enroll, self.compare, self.live, self.cancel):
            actions.addWidget(btn)
        root.addLayout(actions)
        self.progress = bar()
        self.progress.setMaximum(self.frames)
        root.addWidget(self.progress)
        footer = QHBoxLayout()
        self.multi = QCheckBox("三轮录入")
        self.multi.setToolTip(
            "每轮重新取景并按 E。三轮间隔限时 120 秒，通过一致性检查后只保存一个模板。"
        )
        self.multi.toggled.connect(self.enrollment_hint)
        footer.addWidget(self.multi)
        footer.addStretch()
        root.addLayout(footer)
        footer.addWidget(
            label(
                "演示使用合成图像，不调用摄像头，关闭后清除演示模板。"
                if demo
                else "仅供实验   ·   不保存原始画面   ·   动作挑战仅供实验   ·   不用于 Windows 登录",
                "muted",
            )
        )
        self.enroll.setShortcut("E")
        self.compare.setShortcut("C")
        self.enroll.clicked.connect(lambda: self.start("e"))
        self.compare.clicked.connect(lambda: self.start("c"))
        self.cancel.clicked.connect(lambda: self.reset("已取消采集"))
        self.tracking.currentIndexChanged.connect(self.change)
        self.group.idClicked.connect(self.change)
        self.controls()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.begin_stream()

    def begin_stream(self):
        self.stop = Event()
        self.out = Queue(1)
        self.timer.start(25)
        self.worker = Thread(
            target=stream,
            args=(
                self.demo,
                self.index,
                self.stop,
                self.config,
                self.out,
                self.request_focus,
            ),
            daemon=True,
        )
        self.worker.start()

    def reconnect(self):
        if self.timer.isActive() or self.demo:
            return
        if self.worker.is_alive():
            self.result.setText("正在释放设备，请稍后再试")
            return
        self.retry.hide()
        self.invalidate()
        self.times.clear()
        self.telemetry.setText("等待画面")
        self.focus_status.setText("正在连接")
        self.hint.setText("请将一只眼睛置于中央")
        self.feed.setText("正在重新连接摄像头…")
        self.reset("重连后请重新开始采集")
        self.begin_stream()

    def enrollment_hint(self, checked):
        self.reset("按 E 开始三轮录入，每轮重新取景" if checked else "已切换到单轮录入")

    def controls(self):
        idle = self.mode is None and not self.rounds
        self.multi.setEnabled(idle)
        self.enroll.setText(
            f"第 {len(self.rounds) + 1} 轮   E"
            if self.multi.isChecked()
            else "录入   E"
        )
        for btn in self.group.buttons():
            btn.setEnabled(idle)
        self.tracking.setEnabled(idle)
        self.light.setEnabled(idle)
        self.dim.setEnabled(idle)
        self.bench.setEnabled(idle and self.ready)
        self.enroll.setEnabled(self.mode is None and self.ready)
        self.compare.setEnabled(idle and self.ready)
        self.live.setEnabled(idle and self.ready)
        self.cancel.setEnabled(not idle)

    def invalidate(self, action=None):
        self.config[0] = (
            self.config[0][0] + 1,
            self.tracking.currentIndex(),
            action,
            self.light.isChecked(),
            self.dim.isChecked(),
        )

    def change(self, *_):
        self.light.setText(
            "弱光补偿 · 自动" if self.light.isChecked() else "弱光补偿 · 关闭"
        )
        self.times.clear()
        self.invalidate()
        self.frames = TOP if self.tracking.currentIndex() >= 2 else FRAMES
        self.progress.setMaximum(self.frames)
        self.ready = False
        self.show_metrics(None)
        self.feed.setText("正在更新画面…")
        self.hint.setText("请将一只眼睛置于中央")
        self.reset(f"每轮 {self.frames} 帧   ·   请确认眼别和取景位置")

    def start(self, mode):
        if self.mode or not self.ready or (self.rounds and mode != "e"):
            return
        self.invalidate()
        self.copy_result.hide()
        self.mode = mode
        self.eye = ("l", "r")[self.group.checkedId()]
        if self.tracking.currentIndex() >= 2:
            self.eye = (
                "ai-" if self.tracking.currentIndex() == 2 else "fast-"
            ) + self.eye
        self.progress.setValue(0)
        self.result.setText("准备采集…")
        if mode == "b":
            self.progress.setMaximum(BENCH_FRAMES)
        if mode in ("c", "l"):
            if self.demo and mode == "l" and self.eye not in self.refs:
                self.reset("请先录入此眼的演示模板")
                return
            try:
                if not self.demo:
                    self.vault.check_retry(self.uid)
                if not self.demo and self.eye not in self.vault.slots(self.uid):
                    self.reset("请先在当前模式录入此眼模板")
                    return
            except ValueError as exc:
                self.reset(str(exc))
                return
            except (OSError, sqlite3.Error):
                self.reset("无法读取模板目录")
                return
        if mode == "l":
            self.invalidate("anchor")
            self.deadline = time.monotonic() + 8
            self.result.setText("动作准备   ·   正视镜头并露出眼周")
            self.progress.setMaximum(4)
        self.controls()

    def fail_capture(self, message):
        if not self.demo and self.mode in ("c", "l"):
            try:
                message += self.vault.attempt(self.uid, True)
            except ValueError as exc:
                message = str(exc)
            except sqlite3.Error:
                message = "无法更新重试状态，本轮已取消"
        self.reset(message)

    def reset(self, message, *, keep_rounds=False):
        if not keep_rounds:
            self.rounds.clear()
            self.round_expiry = None
        self.copy_result.hide()
        self.benchmark_rows.clear()
        self.stack.setCurrentIndex(0)
        if self.mode == "l":
            self.invalidate()
        self.challenge = self.detector = self.anchor = self.deadline = None
        self.progress.setMaximum(self.frames)
        self.mode = None
        self.count = 0
        self.samples.clear()
        self.progress.setValue(0)
        self.result.setText(message)
        self.controls()

    def advance(self, sample, gray, now):
        if self.challenge is None:
            if sample is None:
                return
            self.detector = Detector(gray, sample)
            self.anchor = sample.code
            self.challenge = Challenge(now)
            self.deadline = None
            self.invalidate("center")
        else:
            c = self.challenge
            previous = c.target
            c.update(self.detector.observe(gray), now)
            self.progress.setValue(c.index)
            if c.done:
                self.deadline = now + 15
                self.detector = None
                self.stack.setCurrentIndex(0)
                self.invalidate("verify")
                self.progress.setMaximum(self.frames)
                self.progress.setValue(0)
                self.result.setText("动作完成，请继续正视镜头")
                return
            if previous != c.target:
                self.invalidate(c.target)
        c = self.challenge
        self.stack.setCurrentIndex(1)
        self.counter.setText(f"动作挑战      {c.index + 1}  /  4")
        self.gesture.setText(
            {"left": "←", "right": "→", "blink": "闭眼", "center": "回正"}[c.target]
        )
        self.instruction.setText(PROMPTS[c.target])
        for i, item in enumerate(self.stepbars):
            item.setValue(100 if i < c.index else 0)
        self.result.setText(
            f"{'模拟' if self.demo else '动作'}挑战   {c.index + 1} / 4    ·    {PROMPTS[c.target]}"
        )
        self.hint.setText(
            "合成演示自动响应，无需操作"
            if self.demo
            else "保持头部稳定，按提示转动眼睛，随后回正"
        )

    def finish(self):
        try:
            code, n = fuse(self.samples)
            quality = ""
            if self.mode == "e":
                if self.multi.isChecked():
                    require(
                        self.round_expiry is None
                        or time.monotonic() < self.round_expiry,
                        "三轮录入超时，已丢弃本组",
                    )
                    if len(self.rounds) == 1:
                        require(
                            distance(self.rounds[0], code) <= ROUND_DRIFT,
                            "前两轮纹理不一致，请重新录入",
                        )
                    self.rounds.append(code)
                    if len(self.rounds) < 3:
                        self.round_expiry = time.monotonic() + 120
                        self.reset(
                            f"录入 {len(self.rounds)}/3 · 有效 {int(code[0].sum())} 列 · 请重新取景后按 E",
                            keep_rounds=True,
                        )
                        return
                    code, worst = combine_rounds(self.rounds)
                    quality = f"三轮最大距离 {worst:.4f} · "
                quality += f"有效 {int(code[0].sum())}/512 列"
            if self.mode == "l":
                require(
                    self.challenge.done and time.monotonic() < self.deadline,
                    "本轮已过期",
                )
                require(
                    distance(self.anchor, code) <= MAX_DRIFT,
                    "动作前后纹理不一致，请重试",
                )
        except ValueError as exc:
            self.fail_capture(str(exc))
            return
        try:
            if self.demo:
                if self.mode == "e":
                    self.refs[self.eye] = code
                    msg = "演示模板已存入内存"
                else:
                    if self.eye not in self.refs:
                        raise FileNotFoundError
                    msg = f"汉明距离  {distance(self.refs[self.eye], code):.4f}"
            else:
                msg = self.vault.apply(self.uid, self.mode, self.eye, code)
            prefix = (
                ("模拟动作完成" if self.demo else "动作完成")
                if self.mode == "l"
                else "未测动作"
            )
            self.reset(
                f"{msg} · {quality}"
                if self.mode == "e"
                else f"{prefix}   ·   {msg}    ·    融合 {n} 帧"
            )
            self.progress.setValue(self.frames)
        except FileExistsError:
            self.reset("该眼已有模板，已阻止覆盖")
        except FileNotFoundError:
            self.reset("请先录入此眼的模板")
        except ValueError as exc:
            self.reset(str(exc))
        except (OSError, ImportError, KeyError, sqlite3.Error):
            self.reset("模板操作失败，请检查 Windows 账户和文件权限")

    def tick(self):
        now = time.monotonic()
        if self.round_expiry is not None and now >= self.round_expiry:
            self.reset("三轮录入超时，已丢弃本组")
            return
        if self.mode == "l":
            try:
                if self.deadline is not None:
                    require(now < self.deadline, "采集超时，请重新开始")
                else:
                    self.challenge.check_time(now)
            except ValueError as exc:
                self.fail_capture(str(exc))
                return
        try:
            packet = self.out.get_nowait()
        except Empty:
            return
        if isinstance(packet, str):
            self.timer.stop()
            self.stop.set()
            self.ready = False
            self.retry.setVisible(not self.demo)
            self.telemetry.setText("无画面")
            self.focus_status.setText("设备不可用")
            self.feed.setText(packet)
            self.hint.setText("采集已停止")
            self.reset("未保存本轮数据")
            self.show_metrics(None)
            return
        generation, view, sample, hint, gray, latency, size, focus, gain = packet
        if generation != self.config[0][0]:
            return
        if self.prefs["metrics"]:
            if latency is None:
                self.times.clear()
                self.telemetry.setText("动作跟踪中")
            else:
                self.times.append((now, latency, sample is not None))
                duration = now - self.times[0][0]
                fps = (len(self.times) - 1) / duration if duration > 0 else 0
                ms = sum(t[1] for t in self.times) / len(self.times)
                good = sum(t[2] for t in self.times)
                self.telemetry.setText(
                    f"{fps:.1f} FPS   ·   {ms:.0f} ms   ·   质检 {good}/{len(self.times)}"
                )
        h, w = view.shape[:2]
        image = QImage(view.data, w, h, view.strides[0], QImage.Format_BGR888)
        self.feed.setPixmap(
            QPixmap.fromImage(image).scaled(
                self.feed.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        self.focus_status.setText(f"{size[0]}×{size[1]}   ·   {focus}")
        self.hint.setText((f"补偿 ×{gain:.2f}   ·   " if gain > 1 else "") + hint)
        self.show_metrics(sample)
        if not self.ready:
            self.ready = True
            self.controls()
        if self.mode and hint == MODEL_ERROR:
            self.reset(MODEL_ERROR)
            return
        if self.mode == "b":
            self.benchmark_rows.append((now, latency, sample is not None, gain))
            count = len(self.benchmark_rows)
            self.progress.setValue(count)
            self.result.setText(
                f"性能评测   {count} / {BENCH_FRAMES} 帧    ·    请保持取景稳定"
            )
            if count == BENCH_FRAMES:
                report = benchmark_summary(
                    self.benchmark_rows,
                    self.demo,
                    self.tracking.currentIndex(),
                    size,
                    focus,
                    self.light.isChecked(),
                    self.dim.isChecked(),
                )
                self.reset(report)
                self.copy_result.show()
            return
        if self.mode == "l" and gray is not None:
            try:
                self.advance(sample, gray, now)
            except ValueError as exc:
                self.fail_capture(str(exc))
            except cv2.error:
                self.reset("跟踪异常，请重试")
            return
        if self.mode:
            self.count += 1
            if sample is not None:
                sample.overlay = None
                self.samples.append(sample)
            extra = (
                self.count >= self.frames
                and len(self.samples) < MIN_SUPPORT
                and not self.demo
            )
            limit = self.frames * 2 if extra else self.frames
            self.progress.setMaximum(limit)
            self.progress.setValue(self.count)
            stage = "合格帧不足，补采中" if extra else "采集中"
            self.result.setText(
                f"{stage}   {self.count} / {limit}   ·   通过质检 {len(self.samples)} 帧"
            )
            if self.count >= limit:
                self.finish()

    def show_metrics(self, sample):
        self.score.setText(str(sample.score) if sample else "—")
        self.diameter.setText(
            f"虹膜直径   {sample.radius * 2} px" if sample else "虹膜直径   —"
        )
        for (val, gauge), field in zip(
            self.gauges, ("texture", "coverage", "exposure")
        ):
            value = getattr(sample, field, 0)
            val.setText(str(value) if sample else "—")
            gauge.setValue(value)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.mode or self.rounds:
                self.reset("已取消采集")
            else:
                self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.stop.set()
        self.timer.stop()
        self.worker.join(timeout=1)
        self.challenge = self.detector = self.anchor = None
        if self.owns_vault:
            self.vault.db.close()
        self.refs.clear()
        self.rounds.clear()
        self.samples.clear()
        super().closeEvent(event)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--index", type=int, default=0)
    args = parser.parse_args()
    if not args.demo and sys.platform != "win32":
        parser.error("摄像头模板需要 Windows DPAPI，其他平台请用 --demo")
    app = QApplication(sys.argv[:1])
    if sys.platform == "win32":
        app.setFont(QFont("Microsoft YaHei UI"))
    window = Window(args.demo, args.index)
    window.show()
    sys.exit(app.exec())
