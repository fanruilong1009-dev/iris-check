"""Smoke test the portable UI with synthetic data and no access to a camera."""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from desktop import Home, QApplication, QIcon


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
        home = Home()
        home.show()
        app.processEvents()
        assert home.isVisible() and not device.called
        if os.getenv("HOME_SCREENSHOT"):
            assert home.grab().save(os.environ["HOME_SCREENSHOT"])
        home.demo_button.click()
        w = home.window
        until(lambda: w.ready)
        w.tracking.setCurrentIndex(3)
        until(lambda: w.ready)
        w.enroll.click()
        until(lambda: w.mode is None)
        assert "fast-l" in w.refs, w.result.text()
        w.live.click()
        until(lambda: w.mode is None)
        assert "模拟动作完成" in w.result.text(), w.result.text()
        w.close()
        until(lambda: home.isVisible() and home.window is None)
        assert not w.refs and not device.called
        home.close()
        print(
            "PASS desktop, fast AI, simulated motion, return, camera unused",
            sys.platform,
        )


if __name__ == "__main__":
    test()
