"""Portable desktop. No camera starts until the operator selects live capture."""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from accuracy import Accuracy
from camera import STYLE, Window, label, panel
from diagnostics import Diagnostics
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from vault import DEFAULT, DEFAULTS, ENGINES, MAX_FAILURES, SLOTS, Vault

THEME = (
    STYLE
    + """
QSpinBox,QDoubleSpinBox,QComboBox {border:1px solid #31455d; padding:7px; border-radius:6px}
QPushButton {min-height:18px;padding:8px 13px}
QPushButton#danger {color:#ffac9f}
QTabWidget::pane {border:0;border-top:1px solid #29374c}
QTabBar::tab {background:#0b111b; padding:12px 15px;color:#99afc5; border-bottom:2px solid #0b111b}
QTabBar::tab:selected {color:#70e8c7;border-bottom:2px solid #70e8c7;font-weight:600}
QTableWidget {border:1px solid #223149;border-radius:8px;selection-background-color:#18473e; selection-color:#ddfff5}
QHeaderView::section {background:#142337;color:#a9bfd4; border:0;padding:9px}
QCheckBox {background:transparent;padding:5px; spacing:9px}
QCheckBox::indicator {width:16px;height:16px;border:1px solid #607995;background:#132133;border-radius:5px}
QCheckBox::indicator:checked {background:#67ebc4;border:3px solid #246452;width:12px;height:12px}
"""
)


def button(text, callback, style=""):
    b = QPushButton(text)
    b.setObjectName(style)
    b.clicked.connect(lambda: callback())
    return b


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    widget.verticalHeader().hide()
    widget.setShowGrid(False)
    widget.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return widget


def fill(widget, rows):
    widget.clearSelection()
    widget.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            cell = QTableWidgetItem(text)
            cell.setTextAlignment(Qt.AlignCenter)
            widget.setItem(i, j, cell)


class Home(QWidget):
    def __init__(self, vault=None):
        super().__init__()
        self.vault = vault or (
            Vault.local() if sys.platform == "win32" else Vault(None)
        )
        self.window = None
        self.setWindowTitle("Iris Check  •  v1.0 RC1")
        self.setMinimumWidth(780)
        self.setStyleSheet(THEME)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 18)
        root.setSpacing(16)
        title = QHBoxLayout()
        icon = label("")
        icon.setPixmap(QApplication.windowIcon().pixmap(42, 42))
        title.addWidget(icon)
        title.addSpacing(8)
        title.addWidget(label("Iris Check", "title"))
        title.addStretch()
        title.addWidget(label("●  离线运行    /    v1.0 RC1", "accent"))
        root.addLayout(title)
        people = QHBoxLayout()
        people.addWidget(label("当前用户  ", "muted"))
        self.users = QComboBox()
        people.addWidget(self.users, 1)
        people.addWidget(button("新建", lambda: self.edit_user(False)))
        people.addWidget(button("重命名", lambda: self.edit_user(True)))
        self.remove = button("删除用户", self.delete_user, "danger")
        people.addWidget(self.remove)
        root.addLayout(people)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.capture_page()
        self.storage_page()
        self.history_page()
        self.settings_page()
        self.privacy_page()
        self.accuracy = Accuracy()
        self.tabs.addTab(self.accuracy, "精度评测")
        self.diagnostics = Diagnostics()
        self.tabs.addTab(self.diagnostics, "设备诊断")
        self.status = label("", "muted")
        root.addWidget(self.status)
        self.users.currentIndexChanged.connect(self.refresh)
        self.tabs.currentChanged.connect(self.refresh)
        self.reload(DEFAULT)
        self.load_settings(self.vault.settings())

    @property
    def uid(self):
        return self.users.currentData()

    def page(self, title):
        page = QWidget()
        self.tabs.addTab(page, title)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(12)
        return layout

    def capture_page(self):
        layout = self.page("采集与比对")
        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.demo_button = button("开始演示", lambda: self.open_mode(True), "primary")
        self.real_button = button("使用摄像头", lambda: self.open_mode(False))
        self.real_button.setEnabled(sys.platform == "win32")
        self.index = QSpinBox()
        self.index.setRange(0, 15)
        self.index.setAccessibleName("摄像头编号")
        for demo in (True, False):
            box, col = panel()
            col.addWidget(label("合成演示" if demo else "本机采集", "accent"))
            col.addWidget(
                label(
                    "自动模拟四步动作，不启动摄像头。\n关闭后清空演示模板，不记入历史。"
                    if demo
                    else "仅采集本人或取得授权的眼图。\n模板使用当前 Windows 账户加密。",
                    "muted",
                )
            )
            col.addStretch()
            if demo:
                col.addWidget(label("首次使用建议先体验演示", "muted"))
                col.addWidget(self.demo_button)
            else:
                self.request_focus = QCheckBox("请求自动对焦（设备支持时）")
                self.request_focus.setChecked(True)
                self.request_focus.setToolTip(
                    "取消勾选将沿用设备的对焦设置。部分驱动会保留设置。"
                )
                col.addWidget(self.request_focus)
                row = QHBoxLayout()
                row.addWidget(label("摄像头编号", "muted"))
                row.addStretch()
                row.addWidget(self.index)
                col.addLayout(row)
                col.addWidget(self.real_button)
            cards.addWidget(box, 1)
        layout.addLayout(cards, 1)
        layout.addWidget(
            label(
                "E   录入       C   普通比对       L   动作比对       B   设备评测       Esc   取消或返回"
            )
        )
        layout.addWidget(
            label(
                "仅供实验。动作完成无法证明真人在场，本程序不提供 Windows 解锁。",
                "muted",
            )
        )

    def storage_page(self):
        layout = self.page("模板管理")
        self.templates = table(["引擎与眼别", "完整性检查", "有效角度列", "操作"])
        self.templates.verticalHeader().setDefaultSectionSize(38)
        self.templates.setMinimumHeight(275)
        layout.addWidget(self.templates)
        layout.addWidget(
            label(
                "有效列反映可用纹理范围，不能证明身份。异常时请先检查 Windows 账户和备份。",
                "muted",
            )
        )

    def history_page(self):
        layout = self.page("比对历史")
        self.log = table(["本机时间", "方式", "模板", "汉明距离"])
        layout.addWidget(self.log)
        row = QHBoxLayout()
        self.log_info = label("", "muted")
        row.addWidget(self.log_info)
        row.addStretch()
        self.clear_log = button("清空当前用户历史", self.clear, "danger")
        row.addWidget(self.clear_log)
        layout.addLayout(row)

    def privacy_page(self):
        layout = self.page("隐私与安全")
        row = QHBoxLayout()
        row.setSpacing(14)
        box, col = panel()
        col.addWidget(label("当前档案   /   比对限制", "accent"))
        self.retry_status = label("")
        col.addWidget(self.retry_status)
        col.addWidget(
            label("连续 5 次失败，暂停比对 60 秒。\n各引擎和眼别共用计数。", "muted")
        )
        col.addStretch()
        col.addWidget(button("查看模板校验", lambda: self.tabs.setCurrentIndex(1)))
        row.addWidget(box, 1)
        box, col = panel()
        col.addWidget(label("当前 Windows 账户   /   历史", "accent"))
        self.counts = label("")
        col.addWidget(self.counts)
        col.addWidget(
            label("清空范围包括全部档案。\n保留已录入的模板和重试计数。", "muted")
        )
        col.addStretch()
        self.purge_button = button("关闭记录并清空所有档案历史", self.purge, "danger")
        col.addWidget(self.purge_button)
        row.addWidget(box, 1)
        layout.addLayout(row, 1)
        layout.addWidget(
            label(
                "采集或动作失败、距离超过 0.32 均计入。此规则未经校准，不能用于身份判断。",
                "muted",
            )
        )
        layout.addWidget(
            label(
                "模板和历史正文受 Windows DPAPI 保护。昵称、设置和重试状态为明文。",
                "muted",
            )
        )
        self.retry_timer = QTimer(self)
        self.retry_timer.timeout.connect(self.show_retry)

    def show_retry(self):
        try:
            count, left = self.vault.throttle(self.uid)
        except (sqlite3.Error, ValueError):
            self.retry_status.setText("无法读取重试状态")
            self.retry_timer.stop()
            return
        if left:
            self.retry_status.setText(f"暂停比对   ·   剩余 {left} 秒")
            if not self.retry_timer.isActive():
                self.retry_timer.start(1000)
        else:
            self.retry_status.setText(f"连续失败    {count} / {MAX_FAILURES} 次")
            self.retry_timer.stop()

    def purge(self):
        response = QMessageBox.question(
            self,
            "清空所有档案的比对历史",
            "将关闭历史记录，并永久删除当前 Windows 账户下所有档案的比对历史。\n保留模板及重试状态。此操作无法撤销，确定继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if response == QMessageBox.Yes:

            def clear_all():
                self.vault.disable_and_clear_history()
                self.history.setChecked(False)
                self.refresh()

            self.guard(clear_all)

    def settings_page(self):
        layout = self.page("设置中心")
        form = QFormLayout()
        form.setVerticalSpacing(14)
        self.engine = QComboBox()
        self.engine.addItems(ENGINES)
        self.eye = QComboBox()
        self.eye.addItems(["本人左眼", "本人右眼"])
        self.default_camera = QSpinBox()
        self.default_camera.setRange(0, 15)
        self.metrics = QCheckBox("显示预览帧率、平均处理耗时及质检通过帧数")
        self.history = QCheckBox("保存实拍比对历史，每人最近 100 条（默认关闭）")
        for title, widget in [
            ("默认模式", self.engine),
            ("默认眼别", self.eye),
            ("默认设备编号", self.default_camera),
            ("性能监控", self.metrics),
            ("历史记录", self.history),
        ]:
            form.addRow(title + "    ", widget)
        layout.addLayout(form)
        layout.addWidget(
            label(
                "设置对当前 Windows 账户下的所有档案生效。关闭记录后保留已有历史，需另行清空。",
                "muted",
            )
        )
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("填入默认值", lambda: self.load_settings(DEFAULTS)))
        row.addWidget(button("保存设置", self.save, "primary"))
        layout.addLayout(row)

    def load_settings(self, values):
        self.default_camera.setValue(values["camera"])
        self.engine.setCurrentIndex(values["engine"])
        self.eye.setCurrentIndex(values["eye"])
        self.metrics.setChecked(bool(values["metrics"]))
        self.history.setChecked(bool(values["history"]))
        self.index.setValue(self.vault.settings()["camera"])

    def save(self):
        def write():
            self.vault.configure(
                {
                    "camera": self.default_camera.value(),
                    "engine": self.engine.currentIndex(),
                    "eye": self.eye.currentIndex(),
                    "metrics": int(self.metrics.isChecked()),
                    "history": int(self.history.isChecked()),
                }
            )
            self.index.setValue(self.default_camera.value())
            self.status.setText("设置已保存，下次进入采集窗口时生效。")

        self.guard(write)

    def guard(self, callback):
        try:
            callback()
        except ValueError as exc:
            QMessageBox.warning(self, "操作未完成", str(exc))
        except (OSError, sqlite3.Error, ImportError, KeyError):
            QMessageBox.warning(
                self, "操作未完成", "无法访问本机数据，请检查当前账户和目录权限。"
            )

    def reload(self, uid):
        self.users.blockSignals(True)
        self.users.clear()
        for key, name in self.vault.profiles().items():
            self.users.addItem(name, key)
        self.users.setCurrentIndex(max(0, self.users.findData(uid)))
        self.users.blockSignals(False)
        self.refresh()

    def refresh(self, *_):
        self.guard(self.render)

    def render(self):
        uid = self.uid
        self.remove.setEnabled(uid != DEFAULT)
        self.log.setRowCount(0)
        self.templates.setRowCount(0)
        self.clear_log.setEnabled(False)
        self.retry_timer.stop()
        self.counts.clear()
        self.retry_status.clear()
        self.purge_button.setEnabled(False)
        self.log_info.setText("")
        slots = self.vault.slots(uid)
        enabled = self.vault.settings()["history"]
        self.status.setText(
            f"已录入 {len(slots)} / 6 个模板     ·     历史记录{'已开启' if enabled else '已关闭'}     ·     档案共用当前 Windows 账户"
        )
        if self.tabs.currentIndex() == 4:
            current, total = self.vault.history_counts(uid)
            self.counts.setText(f"当前档案   {current} 条     /     全部   {total} 条")
            self.purge_button.setEnabled(bool(total or enabled))
            self.show_retry()
        elif self.tabs.currentIndex() == 1:
            status = self.vault.inspect_slots(uid)
            fill(
                self.templates,
                [
                    (label, *status.get(slot, ("未录入", "—")), "")
                    for slot, label in SLOTS.items()
                ],
            )
            for i, slot in enumerate(SLOTS):
                if slot in slots:
                    self.templates.setCellWidget(
                        i,
                        3,
                        button("撤销模板", lambda s=slot: self.revoke(s), "danger"),
                    )
        elif self.tabs.currentIndex() == 2:
            self.clear_log.setEnabled(True)
            rows = self.vault.history(uid)
            fill(
                self.log,
                [
                    (
                        datetime.fromisoformat(t)
                        .astimezone()
                        .strftime("%Y-%m-%d %H:%M:%S"),
                        "动作比对" if m == "l" else "普通比对",
                        SLOTS[s],
                        f"{d:.4f}",
                    )
                    for t, m, s, d in rows
                ],
            )
            self.log_info.setText(
                f"共 {len(rows)} 条完成的实拍比对。距离越小，纹理越近。"
                if rows
                else "暂无历史。可在设置中心开启记录。"
            )
            self.clear_log.setEnabled(bool(rows))

    def edit_user(self, rename):
        text, ok = QInputDialog.getText(
            self,
            "重命名" if rename else "新建用户",
            "本地昵称（建议使用代号）",
            text=self.users.currentText() if rename else "",
        )
        if ok:
            self.guard(
                lambda: self.reload(
                    self.vault.save_profile(text, self.uid if rename else None)
                )
            )

    def confirm(self, question, callback):
        result = QMessageBox.question(
            self,
            "确认操作",
            f"用户「{self.users.currentText()}」\n{question}\n此操作无法撤销。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if result == QMessageBox.Yes:
            self.guard(callback)

    def delete_user(self):
        def remove():
            self.vault.remove_profile(self.uid)
            self.reload(DEFAULT)

        self.confirm("删除此用户、全部模板及比对历史？", remove)

    def revoke(self, slot):
        def revoke():
            self.vault.revoke(self.uid, slot)
            self.refresh()

        self.confirm(f"撤销「{SLOTS[slot]}」模板？", revoke)

    def clear(self):
        def clear():
            self.vault.clear_history(self.uid)
            self.refresh()

        self.confirm("清空此用户的全部比对历史？", clear)

    def open_mode(self, demo):
        if self.window is not None:
            return

        def launch():
            if not demo and self.diagnostics.worker is not None:
                raise ValueError("请等待设备诊断结束后再使用摄像头")
            self.window = Window(
                demo=demo,
                index=self.index.value(),
                vault=self.vault,
                uid=self.uid,
                settings=self.vault.settings(),
                request_focus=self.request_focus.isChecked(),
            )
            self.window.setAttribute(Qt.WA_DeleteOnClose)
            self.window.destroyed.connect(self.restore)
            self.window.show()
            self.hide()

        self.guard(launch)

    def restore(self):
        self.window = None
        self.refresh()
        self.show()

    def closeEvent(self, event):
        if self.diagnostics.worker is not None:
            self.diagnostics.worker.stop.set()
            self.diagnostics.worker.wait()
        if self.accuracy.worker is not None:
            self.accuracy.interrupt()
            self.accuracy.worker.wait()
        self.retry_timer.stop()
        self.vault.db.close()
        QApplication.quit()
        super().closeEvent(event)


def storage_error():
    box = QMessageBox()
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("本机档案不可用")
    box.setText("无法打开本机档案，请检查当前账户、目录权限和磁盘空间。")
    box.setInformativeText(
        "请先保留原有数据。可关闭占用程序后重试，或进入不读写档案的合成演示。"
    )
    retry = box.addButton("重试", QMessageBox.AcceptRole)
    demo = box.addButton("仅运行演示", QMessageBox.ActionRole)
    close = box.addButton("退出", QMessageBox.RejectRole)
    box.setDefaultButton(close)
    box.exec()
    if box.clickedButton() == retry:
        return "retry"
    return "demo" if box.clickedButton() == demo else "exit"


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
    while True:
        try:
            home = Home()
            break
        except (OSError, sqlite3.Error, KeyError):
            choice = storage_error()
            if choice == "retry":
                continue
            if choice == "demo":
                app.setQuitOnLastWindowClosed(True)
                home = Window(demo=True)
                break
            return 22
    home.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
