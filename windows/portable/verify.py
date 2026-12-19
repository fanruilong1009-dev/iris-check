"""Compare a clean MSI installation to the corresponding offline ZIP."""

import argparse
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def verify(archive, root):
    expected = set()
    with ZipFile(archive) as z:
        for entry in z.infolist():
            path = PurePosixPath(entry.filename).relative_to("IrisCheck")
            if ".." in path.parts or "\\" in str(path) or ":" in str(path):
                raise ValueError("Unexpected ZIP path")
            if str(path) == "使用说明.txt":
                path = PurePosixPath("README-zh.txt")
            if path in expected:
                raise ValueError("Duplicate ZIP path")
            expected.add(path)
            installed = root / path
            if (
                installed.is_symlink()
                or not installed.is_file()
                or installed.read_bytes() != z.read(entry)
            ):
                raise ValueError(f"File differs or missing: {path}")
    actual = {
        PurePosixPath(p.relative_to(root)) for p in root.rglob("*") if p.is_file()
    }
    if actual != expected:
        raise ValueError("Unexpected files in application directory")
    print(f"Verified {len(expected)} files in MSI installation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("installed", type=Path)
    args = parser.parse_args()
    verify(args.archive, args.installed)
