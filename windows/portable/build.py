"""Assemble a Windows x64 app using the official embeddable interpreter and wheels."""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
QT_FILES = {
    "Qt6Core.dll",
    "Qt6Gui.dll",
    "Qt6Widgets.dll",
    "Qt6Network.dll",
    "Qt6Svg.dll",
    "QtCore.pyd",
    "QtGui.pyd",
    "QtWidgets.pyd",
    "pyside6.abi3.dll",
    "plugins/platforms/qoffscreen.dll",
    "plugins/platforms/qwindows.dll",
    "plugins/styles/qmodernwindowsstyle.dll",
    "plugins/imageformats/qico.dll",
    "plugins/imageformats/qjpeg.dll",
    "plugins/imageformats/qsvg.dll",
}
CRT = {
    "concrt140.dll",
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "msvcp140_codecvt_ids.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "vcomp140.dll",
}


def runtime(cache, out):
    files = []
    for line in (HERE / "deps.sha256").read_text().splitlines():
        sha, name = line.split()
        f = cache / name
        if hashlib.sha256(f.read_bytes()).hexdigest() != sha:
            raise ValueError("Dependency hash mismatch: " + name)
        files.append(f)
    out.mkdir(parents=True, exist_ok=False)
    for src in files:
        with ZipFile(src) as z:
            for name in z.namelist():
                path = Path(name)
                if name.endswith("/") or (
                    not name.startswith("numpy/_core/tests/")
                    and any(p in ("tests", "test", "__pycache__") for p in path.parts)
                ):
                    continue
                if name.endswith((".lib", ".h", ".pyi", ".exp", ".pdb")):
                    continue
                if name.startswith("PySide6/"):
                    sub = name.split("/", 1)[1]
                    if sub in CRT:
                        (out / sub).write_bytes(z.read(name))
                        continue
                    if sub not in QT_FILES and not sub.endswith(".py"):
                        continue
                if src.name.startswith("pywin32-"):
                    if name == "pywin32_system32/pywintypes312.dll":
                        (out / path.name).write_bytes(z.read(name))
                    if (
                        name
                        not in (
                            "win32/win32crypt.pyd",
                            "win32/_win32sysloader.pyd",
                            "win32/lib/pywintypes.py",
                            "win32/license.txt",
                        )
                        and ".dist-info/" not in name
                    ):
                        continue
                z.extract(name, out)
    (out / "python312._pth").write_text(
        "python312.zip\n.\nwin32\nwin32/lib\n../scripts\n", encoding="ascii"
    )
    shutil.copy2(HERE / "deps.sha256", out / "deps.sha256")


def assemble(cache, app, zig):
    if not (app / "runtime").exists():
        runtime(cache, app / "runtime")
    for folder in ("scripts", "models"):
        (app / folder).mkdir(exist_ok=True)
    for name in (
        "camera",
        "challenge",
        "demo",
        "iris",
        "scan",
        "optics",
        "segment",
        "desktop",
        "diagnostics",
        "accuracy",
        "evaluate",
        "vault",
        "test_vault",
        "test_desktop",
        "test_device",
    ):
        shutil.copy2(ROOT / "scripts" / f"{name}.py", app / "scripts")
    for name in ("iris.onnx", "README.md", "LICENSE-MIT.md"):
        shutil.copy2(ROOT / "models" / name, app / "models")
    for name in (
        "IrisCheck.ico",
        "start.py",
        "THIRD_PARTY.txt",
        "LGPL-3.txt",
        "GPL-3.txt",
    ):
        shutil.copy2(HERE / name, app / "runtime")
    shutil.copy2(HERE / "使用说明.txt", app)
    shutil.copy2(ROOT / "docs" / "guide.md", app / "Guide-zh.md")
    subprocess.run(
        [
            zig,
            "cc",
            "-target",
            "x86_64-windows-gnu",
            "-Os",
            "-s",
            "-municode",
            "-Wl,--subsystem,windows",
            "launcher.c",
            "app.rc",
            "-luser32",
            "-o",
            str(app / "IrisCheck.exe"),
        ],
        cwd=HERE,
        check=True,
    )


def archive(app, output):
    with ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                z.write(path, path.relative_to(app.parent))
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--zig", default="zig")
    p.add_argument("--runtime-only", action="store_true")
    args = p.parse_args()
    app = args.out.resolve() / "IrisCheck"
    if args.runtime_only:
        runtime(args.cache, app / "runtime")
        sys.exit()
    if app.exists():
        p.error("Choose a fresh output directory")
    assemble(args.cache, app, args.zig)
    archive(app, app.parent / "IrisCheck-1.0.0-rc.1-win-x64.zip")
