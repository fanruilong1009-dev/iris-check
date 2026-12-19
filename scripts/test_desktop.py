"""Smoke test the portable UI with synthetic data and no access to a camera."""

import os
import sys
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from demo import eye
from desktop import Home, QApplication, QIcon, Window
from PySide6.QtWidgets import QMessageBox
from scan import analyze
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
        home.tabs.setCurrentIndex(6)
        checks = home.diagnostics
        checks.check.click()
        until(lambda: checks.worker is None)
        assert checks.copy.isEnabled() and "未启用" in checks.report
        assert "加载通过" in checks.report and "演示用户" not in checks.report
        assert not device.called
        if os.getenv("DIAG_SCREENSHOT"):
            app.processEvents()
            assert home.grab().save(os.environ["DIAG_SCREENSHOT"])
        home.tabs.setCurrentIndex(5)
        page = home.accuracy
        page.demo.click()
        until(lambda: page.worker is None)
        assert page.report and page.report["source"] == "synthetic"
        assert page.report["reference_images_per_template"] == 3
        assert (
            page.report["genuine"]["eligible"] == 6
            and page.report["impostor"]["eligible"] == 12
        )
        assert page.copy.isEnabled()
        app.processEvents()
        if os.getenv("TRIALS_SCREENSHOT"):
            assert home.grab().save(os.environ["TRIALS_SCREENSHOT"])
        page.threshold.setValue(0.2)
        assert not page.copy.isEnabled() and page.report is None
        home.tabs.setCurrentIndex(3)
        home.engine.setCurrentIndex(3)
        home.history.setChecked(True)
        home.save()
        home.tabs.setCurrentIndex(4)
        assert home.purge_button.isEnabled()
        with patch("desktop.QMessageBox.question", return_value=QMessageBox.No):
            home.purge_button.click()
            assert home.vault.settings()["history"]
        with patch("desktop.QMessageBox.question", return_value=QMessageBox.Yes):
            home.purge_button.click()
            assert not home.history.isChecked() and not home.purge_button.isEnabled()
        home.tabs.setCurrentIndex(0)
        home.demo_button.click()
        w = home.window
        until(lambda: w.ready)
        assert w.tracking.currentIndex() == 3 and "FPS" in w.telemetry.text()
        w.bench.click()
        until(lambda: w.mode is None)
        report = w.result.text()
        print(report)
        assert "合成演示" in report and "/30" in report and "P95" in report
        assert w.copy_result.isVisible() and not w.refs and not w.samples
        assert not w.benchmark_rows and home.vault.throttle(uid) == (0, 0)
        app.processEvents()
        if os.getenv("BENCH_SCREENSHOT"):
            assert w.grab().save(os.environ["BENCH_SCREENSHOT"])
        w.enroll.click()
        assert not w.copy_result.isVisible()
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
        # Simulate the device branch with no device, files, or DPAPI calls.
        with (
            patch("camera.stream"),
            patch.object(home.vault, "slots", return_value={"l"}),
        ):
            w = Window(vault=home.vault, settings={"metrics": 0, "engine": 0, "eye": 0})
            w.timer.stop()
            w.worker.join(1)
            w.ready = True
            w.start("e")
            w.rounds.append(object())
            w.samples.append(object())
            w.out.put_nowait("模拟断开")
            w.tick()
            assert not w.ready and w.mode is None and not w.rounds and not w.samples
            assert not w.retry.isHidden() and not w.timer.isActive()
            w.retry.click()
            assert w.timer.isActive() and w.retry.isHidden() and w.mode is None
            w.timer.stop()
            w.ready = True
            w.start("b")
            frame = eye()
            for _ in range(30):
                w.out.put_nowait(
                    (
                        w.config[0][0],
                        frame,
                        None,
                        "",
                        None,
                        10,
                        (1920, 1080),
                        "自动对焦已开启",
                        1.0,
                    )
                )
                w.tick()
            assert "摄像头" in w.result.text() and "1920×1080" in w.result.text()
            assert "质检 0/30" in w.result.text() and not w.samples
            assert "自动对焦已开启" in w.result.text()
            w.multi.click()
            sample = analyze(frame[:, :, 1])
            with patch.object(home.vault, "apply", return_value="已保存") as save:

                def enroll():
                    w.start("e")
                    w.samples = [replace(sample) for _ in range(3)]
                    w.finish()

                enroll()
                w.round_expiry = 0
                w.tick()
                assert not w.rounds and "超时" in w.result.text()
                enroll()
                enroll()
                save.assert_not_called()
                enroll()
                save.assert_called_once()
                assert not w.rounds and "三轮最大距离" in w.result.text()
            w.start("c")
            assert not w.light.isEnabled()
            rejected = (
                w.config[0][0],
                frame,
                None,
                "",
                None,
                10,
                (1920, 1080),
                "自动对焦已开启",
                1.0,
            )
            for _ in range(w.frames):
                w.out.put_nowait(rejected)
                w.tick()
            assert w.mode == "c" and "补采中" in w.result.text()
            w.cancel.click()
            assert w.light.isEnabled() and w.count == 0
            assert home.vault.throttle(DEFAULT) == (0, 0)
            w.start("l")
            w.deadline = 0
            w.tick()
            assert home.vault.throttle(DEFAULT) == (1, 0)
            for _ in range(4):
                w.start("c")
                w.finish()
            w.start("l")
            assert w.mode is None and "暂停比对" in w.result.text()
            home.tabs.setCurrentIndex(4)
            assert "暂停比对" in home.retry_status.text()
            w.close()
        home.close()
        print(
            "PASS desktop, fast AI, simulated motion, return, camera unused",
            sys.platform,
        )


if __name__ == "__main__":
    test()
