"""Download pinned build inputs from python.org and PyPI without installing them."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from urllib.request import urlopen

from build import HERE


def fetch(cache):
    for line in (HERE / "deps.sha256").read_text().splitlines():
        sha, name = line.split()
        path = cache / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            continue
        if name == "python.zip":
            url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
        else:
            project, version = path.name.split("-")[:2]
            with urlopen(
                f"https://pypi.org/pypi/{project}/{version}/json", timeout=60
            ) as meta:
                matches = [
                    item["url"]
                    for item in json.load(meta)["urls"]
                    if item["filename"] == path.name
                    and item["digests"]["sha256"] == sha
                ]
            if len(matches) != 1 or not matches[0].startswith(
                "https://files.pythonhosted.org/"
            ):
                raise ValueError(f"Cannot verify {path.name}")
            url = matches[0]
        print("Downloading", name, flush=True)
        part = path.with_suffix(".part")
        with urlopen(url, timeout=120) as incoming, part.open("wb") as stream:
            shutil.copyfileobj(incoming, stream)
        if hashlib.sha256(part.read_bytes()).hexdigest() != sha:
            raise ValueError("Hash mismatch: " + name)
        part.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    fetch(parser.parse_args().cache)
