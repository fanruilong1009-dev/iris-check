"""Offline trials page. No access to the camera, vault or profile history."""

import json
from pathlib import Path

from camera import label, panel
from evaluate import evaluate
from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class Trials(QThread):
    def __init__(self, manifest, threshold, engine):
        super().__init__()
        self.inputs = (manifest, threshold, engine)
        self.report = None
        self.message = "评测已取消"

    def run(self):
        try:
            self.report = evaluate(*self.inputs, cancelled=self.isInterruptionRequested)
        except InterruptedError:
            pass
        except ValueError as exc:
            self.message = (
                str(exc) if type(exc) is ValueError else "请检查清单编码和图像格式"
            )
        except Exception:  # noqa: BLE001 - the worker must not leak native errors or paths
            # Never put a participant's filename or a raw library error in the UI.
            self.message = "评测未完成，请检查清单、图像、模型和本机权限"


class Accuracy(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.report = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(12)
        toolbar = QHBoxLayout()
        self.engine = QComboBox()
        self.engine.addItems(["经典", "AI 标准", "AI 快速"])
        self.threshold = QDoubleSpinBox()
        self.threshold.setDecimals(4)
        self.threshold.setRange(0.0001, 0.9999)
        self.threshold.setSingleStep(0.01)
        self.threshold.setValue(0.25)
        self.threshold.setToolTip(
            "0.25 仅为演示值。正式评测前用独立开发集预先确定阈值。"
        )
        toolbar.addWidget(self.engine)
        toolbar.addWidget(label("  实验阈值"))
        toolbar.addWidget(self.threshold)
        toolbar.addStretch()
        self.demo = QPushButton("合成测试")
        self.demo.clicked.connect(lambda: self.begin(None))
        self.local = QPushButton("选择本地 CSV")
        self.local.setObjectName("primary")
        self.local.clicked.connect(self.choose)
        self.cancel = QPushButton("取消")
        self.cancel.clicked.connect(self.interrupt)
        self.cancel.setEnabled(False)
        for btn in (self.demo, self.local, self.cancel):
            toolbar.addWidget(btn)
        layout.addLayout(toolbar)
        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.metrics = {}
        for group, name in (
            ("impostor", "误接受率   /   FAR"),
            ("genuine", "误拒绝率   /   FRR"),
        ):
            box, col = panel()
            col.addWidget(label(name, "accent"))
            value = label("—", "score")
            counts = label("")
            detail = label("", "muted")
            self.metrics[group] = (value, counts, detail)
            col.addWidget(value)
            col.addWidget(counts)
            col.addWidget(detail)
            cards.addWidget(box, 1)
        layout.addLayout(cards, 1)
        bottom = QHBoxLayout()
        self.summary = label("")
        self.summary.setWordWrap(True)

        self.summary.setTextFormat(Qt.PlainText)
        bottom.addWidget(self.summary, 1)
        self.copy = QPushButton("复制汇总 JSON")
        self.copy.clicked.connect(self.copy_report)
        bottom.addWidget(self.copy)
        layout.addLayout(bottom)
        layout.addWidget(
            label(
                "仅用获授权的本地样本。示例阈值未经校准，合成测试无法衡量真人识别能力。",
                "muted",
            )
        )
        self.engine.currentIndexChanged.connect(self.clear)
        self.threshold.valueChanged.connect(self.clear)
        self.clear()

    def clear(self):
        self.report = None
        self.copy.setEnabled(False)
        self.summary.setText(
            "每人每侧使用 1 张或 3 张跨次参考图及独立测试图。评测不读写本机档案。"
        )
        for value, counts, detail in self.metrics.values():
            value.setText("—")
            counts.setText("等待评测")
            detail.setText("显示错误次数、有效尝试与未评分数")

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择已获授权的本地样本清单", "", "CSV (*.csv)"
        )
        if path:
            self.begin(Path(path))

    def begin(self, manifest):
        if self.worker is not None:
            return
        self.clear()
        self.summary.setText(
            "正在本机处理合成样本…" if manifest is None else "正在本机处理授权样本…"
        )
        for widget in (self.local, self.demo, self.engine, self.threshold):
            widget.setEnabled(False)
        self.cancel.setEnabled(True)
        engine = ("classic", "ai", "fast")[self.engine.currentIndex()]
        self.worker = Trials(manifest, self.threshold.value(), engine)
        self.worker.finished.connect(self.done)
        self.worker.start()

    def interrupt(self):
        if self.worker is not None:
            self.worker.requestInterruption()
            self.cancel.setEnabled(False)
            self.summary.setText("正在取消评测…")

    def done(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        for widget in (self.local, self.demo, self.engine, self.threshold):
            widget.setEnabled(True)
        cancelled = not self.cancel.isEnabled()
        self.cancel.setEnabled(False)
        if cancelled or worker.report is None:
            self.summary.setText("评测已取消" if cancelled else worker.message)
            return
        r = self.report = worker.report
        for key, (value, counts, detail) in self.metrics.items():
            s = r[key]
            rate = s["far" if key == "impostor" else "frr"]
            value.setText(f"{rate:.2%}" if rate is not None else "无有效尝试")
            counts.setText(
                f"错误 {s['trial_errors']} 次   /   有效尝试 {s['eligible']} 次"
            )
            detail.setText(
                f"未评分拒绝 {s['rejected_no_score']} 次   ·   未录入排除 {s['not_enrolled']} 次"
            )
        source = "合成演示" if r["source"] == "synthetic" else "本地清单"
        self.summary.setText(
            f"{source}  ·  {r['subjects']} 个编号  ·  每模板 {r['reference_images_per_template']} 张参考图\n"
            f"录入失败 {r['reference_failures']}/{r['references']}   ·   测试图提取失败 {r['probe_failures']}/{r['probes']}"
        )
        self.copy.setEnabled(True)

    def copy_report(self):
        if self.report is not None:
            QApplication.clipboard().setText(json.dumps(self.report, indent=2))
