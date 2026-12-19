"""Exercise capture lifecycle without hardware and DPAPI on Windows only."""

import os
import sys
import tempfile
import unittest
from queue import Queue
from threading import Event
from unittest.mock import patch

from camera import process, stream
from demo import eye
from scan import analyze


class DeviceTests(unittest.TestCase):
    @patch("camera.cv2.VideoCapture")
    def test_disconnect(self, factory):
        device = factory.return_value
        device.read.side_effect = [(True, eye()), (False, None)]
        output = Queue()
        stream(False, 0, Event(), [(2, 0, None)], output)
        generation, view, sample, _, _, latency, size = output.get_nowait()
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
