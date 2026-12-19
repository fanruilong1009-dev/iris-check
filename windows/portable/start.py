"""Entry point for the isolated Windows runtime."""

import ctypes
import os
import sys
from pathlib import Path


def run():
    runtime = Path(__file__).resolve().parent
    os.environ["QT_PLUGIN_PATH"] = str(runtime / "PySide6" / "plugins")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(
        runtime / "PySide6" / "plugins" / "platforms"
    )
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if sys.argv[1:] == ["--self-test"]:
        os.environ.pop("HOME_SCREENSHOT", None)
        os.environ.pop("BENCH_SCREENSHOT", None)
        os.environ.pop("TRIALS_SCREENSHOT", None)
        os.environ.pop("DIAG_SCREENSHOT", None)
        from test_desktop import test

        test()
        return 0
    from desktop import main

    return main()


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (ImportError, OSError, ValueError, RuntimeError, AssertionError) as exc:
        if sys.argv[1:] == ["--self-test"]:
            sys.exit(23)
        ctypes.windll.user32.MessageBoxW(
            None,
            f"无法启动 Iris Check（{type(exc).__name__}）。请完整解压后重试，或参考使用说明。",
            "Iris Check",
            16,
        )
        sys.exit(22)
