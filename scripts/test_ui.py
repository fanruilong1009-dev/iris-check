"""Offscreen smoke test. Never starts a webcam or writes a template."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from camera import QApplication, Window


def test(ai=False):
    app = QApplication.instance() or QApplication([])
    window = Window(demo=True)
    window.show()

    def until(condition):
        end = time.monotonic() + 60
        while not condition():
            app.processEvents()
            time.sleep(0.01)
            assert time.monotonic() < end, window.result.text()

    try:
        until(lambda: window.ready)
        if ai:
            window.tracking.setCurrentIndex(2)
            until(lambda: window.ready)
            assert window.frames == 7
        window.compare.click()
        until(lambda: window.count > 1)
        window.cancel.click()
        assert not window.samples and not window.refs
        window.enroll.click()
        until(lambda: window.mode is None)
        assert ("ai-l" if ai else "l") in window.refs, window.result.text()
        window.compare.click()
        until(lambda: window.mode is None)
        print(window.result.text())
        assert "汉明距离" in window.result.text()
        if os.environ.get("IRIS_DEMO_SCREENSHOT"):
            app.processEvents()
            assert window.grab().save(os.environ["IRIS_DEMO_SCREENSHOT"])
    finally:
        window.close()
    assert not window.worker.is_alive() and not window.refs


if __name__ == "__main__":
    test(ai=os.environ.get("IRIS_TEST_AI") == "1")
