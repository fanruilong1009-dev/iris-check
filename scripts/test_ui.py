"""Offscreen smoke test. Never starts a webcam or writes a template."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from camera import QApplication, Window


def test(ai=False, fast=False):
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
        if ai or fast:
            window.tracking.setCurrentIndex(3 if fast else 2)
            until(lambda: window.ready)
            assert window.frames == 7
        if not (ai or fast):
            window.dim.click()
            window.light.click()
            until(lambda: window.ready)
            window.bench.click()
            until(lambda: window.mode is None)
            print(window.result.text())
            assert "弱光补偿已关闭" in window.result.text()
            window.light.click()
            until(lambda: window.ready)
            window.bench.click()
            until(lambda: window.mode is None)
            print(window.result.text())
            assert "弱光补偿 30 帧" in window.result.text()
            if os.getenv("DIM_SCREENSHOT"):
                app.processEvents()
                assert window.grab().save(os.environ["DIM_SCREENSHOT"])
            window.dim.click()
            until(lambda: window.ready)
        window.compare.click()
        until(lambda: window.count > 1)
        window.cancel.click()
        assert not window.samples and not window.refs
        if not (ai or fast):
            window.multi.click()
            window.enroll.click()
            until(lambda: window.mode is None)
            assert (
                len(window.rounds) == 1
                and not window.refs
                and not window.compare.isEnabled()
            )
            window.cancel.click()
            assert not window.rounds and not window.refs
            for count in (1, 2):
                window.enroll.click()
                until(lambda: window.mode is None)
                assert (
                    len(window.rounds) == count
                    and not window.refs
                    and not window.tracking.isEnabled()
                )
        window.enroll.click()
        until(lambda: window.mode is None)
        if not (ai or fast):
            print(window.result.text())
            assert "三轮最大距离" in window.result.text() and not window.rounds
            app.processEvents()
            if os.getenv("MULTI_SCREENSHOT"):
                assert window.grab().save(os.environ["MULTI_SCREENSHOT"])
        assert ("fast-l" if fast else "ai-l" if ai else "l") in window.refs, (
            window.result.text()
        )
        window.compare.click()
        until(lambda: window.mode is None)
        print(window.result.text())
        assert "汉明距离" in window.result.text()
        if os.environ.get("IRIS_DEMO_SCREENSHOT"):
            app.processEvents()
            assert window.grab().save(os.environ["IRIS_DEMO_SCREENSHOT"])
        window.live.click()
        until(lambda: window.challenge is not None or window.mode is None)
        assert window.challenge is not None, window.result.text()
        window.cancel.click()
        assert (
            window.detector is None
            and window.anchor is None
            and window.challenge is None
        )
        window.live.click()
        until(
            lambda: (
                window.mode is None
                or (
                    window.challenge
                    and window.challenge.index >= 1
                    and window.challenge.target in ("left", "right")
                )
            )
        )
        if os.environ.get("IRIS_ACTION_SCREENSHOT") and window.mode:
            time.sleep(0.09)
            app.processEvents()
            assert window.grab().save(os.environ["IRIS_ACTION_SCREENSHOT"])
        until(lambda: window.mode is None)
        print(window.result.text())
        assert "模拟动作完成" in window.result.text()
        assert not window.samples and window.anchor is None
    finally:
        window.close()
    assert not window.worker.is_alive() and not window.refs


if __name__ == "__main__":
    test(
        ai=os.environ.get("IRIS_TEST_AI") == "1",
        fast=os.environ.get("IRIS_TEST_FAST") == "1",
    )
