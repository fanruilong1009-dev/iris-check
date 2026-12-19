import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from iris import distance, extract, extract_gray
from PIL import Image
from scipy import ndimage as nd


def test():
    with tempfile.TemporaryDirectory() as d:
        photo = Path(d) / "eye.png"
        vault = Path(d) / "ref"
        y, x = np.indices((320, 400)) - np.array([160, 200])[:, None, None]
        r = np.hypot(x, y)

        def generate(seed, angle=0, blur=0):
            noise = np.random.default_rng(seed).normal(size=(320, 400))
            texture = nd.gaussian_filter(noise, 1) * 55
            img = np.where(r < 43, 15, np.where(r < 120, 105 + texture, 205))
            img = nd.rotate(img, angle, reshape=False, cval=205)
            Image.fromarray(
                nd.gaussian_filter(img, blur).clip(0, 255).astype("uint8")
            ).save(photo)

        key = os.urandom(32).hex()

        def call(action, ok=True, eye="left"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("iris.py")),
                    action,
                    str(photo),
                    "--eye",
                    eye,
                    "--vault",
                    str(vault),
                ],
                capture_output=True,
                check=False,
                env=dict(os.environ, IRIS_KEY=key, PYTHONIOENCODING="utf-8"),
            )
            result = json.loads(proc.stdout)
            assert (proc.returncode == 0) == ok and result["unlock_allowed"] is False, (
                result
            )
            return result.get("hamming_distance")

        generate(1)
        with Image.open(photo) as im:
            code, info = extract_gray(np.asarray(im.convert("L")))
        assert info["detail"] > 0 and distance(code, extract(photo)[0]) == 0
        call("enroll")
        call("enroll", False)
        assert call("compare") == 0
        call("compare", False, "right")
        generate(1, 4)
        near = call("compare")
        generate(2)
        far = call("compare")
        print(near, far)
        assert near < far
        data = bytearray(vault.read_bytes())
        data[-1] ^= 1
        vault.write_bytes(data)
        call("compare", False)
        generate(2, blur=6)
        call("quality", False)


if __name__ == "__main__":
    test()
