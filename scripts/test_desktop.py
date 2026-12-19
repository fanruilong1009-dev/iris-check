"""Smoke test the portable UI with synthetic data and no access to a camera."""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from desktop import Home, QApplication, QIcon
from PySide6.QtWidgets import QMessageBox
from vault import DEFAULT, Vault


def test():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    root = Path(__file__).resolve().parents[1]
    icon = root / "runtime" / "IrisCheck.ico"
    if not icon.exists():
        icon = root / "windows" / "portable" / "IrisCheck.ico"
    app.setWindowIcon(QIcon(str(icon)))

    def until(fn):
        stop = time.monotonic() + 90
        while not fn():
            app.processEvents()
            time.sleep(0.01)
            assert time.monotonic() < stop, "UI timeout"

    with patch(
        "camera.cv2.VideoCapture", side_effect=AssertionError("unexpected camera")
    ) as device:
        home = Home(Vault(None))
        home.show()
        app.processEvents()
        assert home.isVisible() and not device.called
        if os.getenv("HOME_SCREENSHOT"):
            assert home.grab().save(os.environ["HOME_SCREENSHOT"])
        with patch("desktop.QInputDialog.getText", return_value=("演示用户", True)):
            home.edit_user(False)
        uid = home.uid
        assert uid != DEFAULT
        home.tabs.setCurrentIndex(1)
        assert home.templates.rowCount() == 6
        home.tabs.setCurrentIndex(3)
        home.engine.setCurrentIndex(3)
        home.history.setChecked(True)
        home.save()
        home.tabs.setCurrentIndex(0)
        home.demo_button.click()
        w = home.window
        until(lambda: w.ready)
        assert w.tracking.currentIndex() == 3 and "FPS" in w.telemetry.text()
        w.enroll.click()
        until(lambda: w.mode is None)
        assert "fast-l" in w.refs, w.result.text()
        w.live.click()
        until(lambda: w.mode is None)
        assert "模拟动作完成" in w.result.text(), w.result.text()
        w.close()
        until(lambda: home.isVisible() and home.window is None)
        assert not w.refs and not device.called
        home.tabs.setCurrentIndex(2)
        assert home.log.rowCount() == 0 and not home.vault.slots(uid)
        with patch("desktop.QMessageBox.question", return_value=QMessageBox.No):
            home.delete_user()
            assert home.uid == uid
        with patch("desktop.QMessageBox.question", return_value=QMessageBox.Yes):
            home.delete_user()
            assert home.uid == DEFAULT and len(home.vault.profiles()) == 1
        home.close()
        print(
            "PASS desktop, fast AI, simulated motion, return, camera unused",
            sys.platform,
        )


if __name__ == "__main__":
    test()
