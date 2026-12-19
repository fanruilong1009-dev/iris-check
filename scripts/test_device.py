"""Exercise capture lifecycle without hardware and DPAPI on Windows only."""

import os
import sys
import tempfile
import unittest
from queue import Queue
from threading import Event
from unittest.mock import Mock, call, patch

import cv2
from camera import process, stream
from demo import eye
from diagnostics import compatibility, probe
from optics import autofocus, open_camera
from scan import analyze


class DeviceTests(unittest.TestCase):
    @patch("diagnostics.open_camera")
    def test_probe(self, opening):
        cap = Mock()
        frame = eye()
        opening.return_value = (cap, frame, "")
        cap.get.return_value = 1
        cap.read.return_value = (True, frame)
        event = Event()
        self.assertIn("960×540", probe(3, event))
        opening.assert_called_once_with(3, event, False)
        self.assertEqual(cap.read.call_count, 2)
        cap.release.assert_called_once()
        cap.read.return_value = (False, None)
        self.assertIn("中断", probe(3, event))
        self.assertEqual(cap.release.call_count, 2)

    @patch("diagnostics.open_camera")
    @patch("diagnostics.Segmenter", side_effect=OSError("private_path"))
    def test_environment_privacy(self, model, opening):
        report = compatibility()
        opening.assert_not_called()
        self.assertIn("加载失败", report["离线模型"])
        self.assertNotIn("private_path", str(report))
        if sys.platform == "win32":
            self.assertIn("通过", report["账户加密"])

    def test_focus_feedback(self):
        cap = Mock()
        cap.get.return_value = 1
        self.assertIn("已开启", autofocus(cap))
        cap.set.assert_not_called()
        cap.get.side_effect = [0, 1]
        self.assertIn("已开启", autofocus(cap))
        cap.set.assert_called_once_with(cv2.CAP_PROP_AUTOFOCUS, 1)
        cap.get.side_effect = None
        cap.get.return_value = 0
        self.assertIn("未确认", autofocus(cap))
        cap.set.return_value = False
        self.assertIn("不可用", autofocus(cap))
        cap.get.side_effect = cv2.error()
        self.assertIn("不可用", autofocus(cap))

    @patch("optics.cv2.VideoCapture")
    def test_camera_fallback(self, factory):
        hd, lower, native = Mock(), Mock(), Mock()
        factory.side_effect = [hd, lower, native]
        hd.read.return_value = (False, None)
        lower.read.side_effect = cv2.error()
        frame = eye()
        native.read.return_value = (True, frame)
        cap, first, status = open_camera(3, Event(), False)
        self.assertIs(cap, native)
        self.assertIs(first, frame)
        self.assertIn("沿用", status)
        self.assertEqual(factory.call_args_list, [call(3)] * 3)
        for item, width, height in ((hd, 1920, 1080), (lower, 1280, 720)):
            self.assertEqual(
                item.set.call_args_list,
                [
                    call(cv2.CAP_PROP_FRAME_WIDTH, width),
                    call(cv2.CAP_PROP_FRAME_HEIGHT, height),
                ],
            )
            item.release.assert_called_once()
        native.set.assert_not_called()
        native.release.assert_not_called()
        cap.release()

    @patch("optics.cv2.VideoCapture")
    def test_camera_closed(self, factory):
        factory.return_value.isOpened.return_value = False
        with self.assertRaises(OSError):
            open_camera(0, Event())
        factory.return_value.release.assert_called_once()
        factory.return_value.read.assert_not_called()

    @patch("camera.cv2.VideoCapture")
    def test_disconnect(self, factory):
        device = factory.return_value
        device.read.side_effect = [(True, eye()), (False, None)]
        output = Queue()
        stream(False, 0, Event(), [(2, 0, None, True, False)], output)
        generation, view, sample, _, _, latency, size, _, _ = output.get_nowait()
        self.assertEqual(size, eye().shape[1::-1])
        self.assertEqual(generation, 2)
        self.assertGreater(latency, 0)
        self.assertIsNotNone(sample)
        self.assertEqual(view.shape, (540, 960, 3))
        self.assertIn("无法读取", output.get_nowait())
        device.release.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI required")
    def test_windows_storage(self):
        code = analyze(eye()[:, :, 1]).code
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"LOCALAPPDATA": folder}),
        ):
            process("e", "l", code)
            self.assertIn("0.0000", process("c", "l", code))
            with self.assertRaises(FileExistsError):
                process("e", "l", code)
            with self.assertRaises(FileNotFoundError):
                process("c", "r", code)


if __name__ == "__main__":
    unittest.main()
