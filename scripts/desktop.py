"""Portable launcher. Opening this screen never starts the camera."""

import sys
from pathlib import Path

from camera import STYLE, Window, label, panel
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class Home(QWidget):
    def __init__(self):
        super().__init__()
        self.window = None
        self.setWindowTitle("Iris Check  •  v0.5")
        self.setMinimumWidth(660)
        self.setStyleSheet(
            STYLE
            + """
        QSpinBox {border:1px solid #31455d; padding:6px; border-radius:6px}
        QPushButton {min-height:24px}
        """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(20)
        title = QHBoxLayout()
        icon = label("")
        icon.setPixmap(QApplication.windowIcon().pixmap(42, 42))
        title.addWidget(icon)
        title.addSpacing(8)
        title.addWidget(label("Iris Check", "title"))
        title.addStretch()
        title.addWidget(label("●  离线运行    /    v0.5", "accent"))
        layout.addLayout(title)
        layout.addWidget(label("选择体验方式"))
        cards = QHBoxLayout()
        cards.setSpacing(16)
        self.demo_button = QPushButton("开始演示")
        self.demo_button.setObjectName("primary")
        self.real_button = QPushButton("使用摄像头")
        self.index = QSpinBox()
        self.index.setRange(0, 15)
        self.index.setAccessibleName("摄像头编号")
        self.index.setToolTip("默认设备为 0。外接设备可尝试 1 或 2。")
        for demo in (True, False):
            box, col = panel()
            col.addWidget(label("合成眼图" if demo else "本机采集", "accent"))
            col.addWidget(
                label(
                    "自动模拟四步随机动作。\n不使用摄像头，关闭后清除模板。"
                    if demo
                    else "只采集本人或获授权的眼图。\n加密模板保存在当前用户目录。",
                    "muted",
                )
            )
            col.addStretch()
            if demo:
                col.addWidget(label("建议首次使用先试此模式", "muted"))
                col.addWidget(self.demo_button)
            else:
                row = QHBoxLayout()
                row.addWidget(label("摄像头编号", "muted"))
                row.addStretch()
                row.addWidget(self.index)
                col.addLayout(row)
                col.addWidget(self.real_button)
            cards.addWidget(box, 1)
        layout.addLayout(cards)
        layout.addWidget(
            label("E  录入      C  普通比对      L  动作比对      Esc  取消或返回")
        )
        layout.addWidget(
            label(
                "仅供实验。动作完成无法证明真人在场，本程序不提供 Windows 解锁。",
                "muted",
            )
        )
        self.demo_button.clicked.connect(lambda: self.open_mode(True))
        self.real_button.clicked.connect(lambda: self.open_mode(False))

    def open_mode(self, demo):
        if self.window is not None:
            return
        self.window = Window(demo=demo, index=self.index.value())
        self.window.setAttribute(Qt.WA_DeleteOnClose)
        self.window.destroyed.connect(self.restore)
        self.window.show()
        self.hide()

    def restore(self):
        self.window = None
        self.show()

    def closeEvent(self, event):
        if self.window is not None:
            self.window.close()
        QApplication.quit()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    if sys.platform == "win32":
        app.setFont(QFont("Microsoft YaHei UI"))
    root = Path(__file__).resolve().parents[1]
    icon = root / "runtime" / "IrisCheck.ico"
    if not icon.exists():
        icon = root / "windows" / "portable" / "IrisCheck.ico"
    app.setWindowIcon(QIcon(str(icon)))
    home = Home()
    home.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
