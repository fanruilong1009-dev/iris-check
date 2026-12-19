"""On-demand local compatibility checks. No profile data or identifiers in reports."""

import os
import struct
import sys
from threading import Event

import cv2
from camera import label, panel
from optics import open_camera
from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from segment import Segmenter
from vault import protect

VERSION = "1.0.0-rc.1"


def probe(index, stop):
    cap = None
    try:
        cap, frame, _ = open_camera(index, stop, False)
        h, w = frame.shape[:2]
        for _ in range(2):
            if stop.is_set():
                return "已取消"
            ok, next_frame = cap.read()
            if not ok or next_frame is None or not next_frame.size:
                return "取帧中断，请重新连接或更换接口"
            if next_frame.shape != frame.shape:
                return "画面尺寸不稳定，请检查驱动"
        try:
            focus = (
                "自动对焦开启"
                if cap.get(cv2.CAP_PROP_AUTOFOCUS) == 1
                else "对焦状态未知或关闭"
            )
        except (OSError, cv2.error):
            focus = "无法查询对焦状态"
        return f"{w}×{h} · 连续读取 3 帧 · {focus}"
    except (OSError, cv2.error):
        return "不可用，请检查权限、占用和设备编号"
    finally:
        if cap is not None:
            cap.release()


def compatibility(index=None, stop=None):
    stop = stop or Event()
    bits = struct.calcsize("P") * 8
    windows = sys.platform == "win32"
    if windows:
        build = sys.getwindowsversion().build
        system = f"Windows · 内部版本 {build} · {bits} 位进程"
    else:
        system = f"{sys.platform} · {bits} 位进程 · 仅支持演示"
    results = {"系统环境": system, "视频组件": f"OpenCV {cv2.__version__}"}
    try:
        model = Segmenter(fast=True)
        del model
        results["离线模型"] = "文件校验和 AI 推理引擎加载通过"
    except Exception:  # noqa: BLE001 - native backends may emit paths
        results["离线模型"] = "加载失败，请使用经典模式或修复安装"
    state = "当前系统不支持 Windows DPAPI"
    if windows:
        state = "测试失败，暂勿录入实拍模板"
        try:
            data = os.urandom(32)
            sealed = protect(data, b"IrisCheckSelfCheck")
            if protect(sealed, b"IrisCheckSelfCheck", True) == data:
                state = "DPAPI 临时数据加解密通过"
        except (ImportError, OSError, ValueError):
            pass
    results["账户加密"] = state
    results["摄像头"] = (
        "未启用 · 需要时单独检测" if index is None else probe(index, stop)
    )
    return results


class Checks(QThread):
    def __init__(self, index):
        super().__init__()
        self.index = index
        self.stop = Event()
        self.report = None

    def run(self):
        try:
            self.report = compatibility(self.index, self.stop)
        except Exception:  # noqa: BLE001 - do not include user paths or devices in errors
            self.report = None


class Diagnostics(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.report = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 0)
        row = QHBoxLayout()
        self.check = QPushButton("检查运行环境")
        self.check.setObjectName("primary")
        self.check.clicked.connect(lambda: self.start(False))
        row.addWidget(self.check)
        row.addStretch()
        row.addWidget(label("摄像头编号"))
        self.index = QSpinBox()
        self.index.setRange(0, 15)
        row.addWidget(self.index)
        self.index.valueChanged.connect(self.clear_device)
        self.test_camera = QPushButton("打开摄像头检测")
        self.test_camera.clicked.connect(lambda: self.start(True))
        self.test_camera.setEnabled(sys.platform == "win32")
        row.addWidget(self.test_camera)
        layout.addLayout(row)
        box, col = panel()
        self.fields = {}
        for name in ("系统环境", "视频组件", "离线模型", "账户加密", "摄像头"):
            line = QHBoxLayout()
            title = label(name, "accent")
            title.setFixedWidth(116)
            line.addWidget(title)
            self.fields[name] = label("待检查")
            line.addWidget(self.fields[name], 1)
            col.addLayout(line)
        layout.addWidget(box, 1)
        bottom = QHBoxLayout()
        self.note = label(
            "环境检查不开相机。单独检测相机会读取 3 帧，不保存画面。", "muted"
        )
        bottom.addWidget(self.note, 1)
        self.copy = QPushButton("复制诊断结果")
        self.copy.setEnabled(False)
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.report))
        bottom.addWidget(self.copy)
        layout.addLayout(bottom)

    def clear_device(self):
        self.fields["摄像头"].setText("设备编号已更改，请重新检测")
        self.copy.setEnabled(False)
        self.report = ""

    def start(self, use_camera):
        if self.worker is not None:
            return
        self.report = ""
        for b in (self.copy, self.check, self.index, self.test_camera):
            b.setEnabled(False)
        for field in self.fields.values():
            field.setText("检查中…")
        self.note.setText(
            "正在检测设备，请等待相机释放…"
            if use_camera
            else "正在检查本地组件，不调用摄像头…"
        )
        self.worker = Checks(self.index.value() if use_camera else None)
        self.worker.finished.connect(self.done)
        self.worker.start()

    def done(self):
        worker = self.worker
        self.worker = None
        results = worker.report
        worker.deleteLater()
        self.check.setEnabled(True)
        self.index.setEnabled(True)
        self.test_camera.setEnabled(sys.platform == "win32")
        for name, field in self.fields.items():
            field.setText(results[name] if results else "无法完成检查")
        if results:
            self.report = (
                "Iris Check "
                + VERSION
                + "\n"
                + "\n".join(f"{k}  {v}" for k, v in results.items())
            )
            self.note.setText(
                "仅检查组件与设备状态。报告不包含画面、用户档案或文件路径。"
            )
            self.copy.setEnabled(True)
        else:
            self.note.setText("检测中断，请检查安装文件后重试。")
