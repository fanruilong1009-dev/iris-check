"""Check three-reference enrollment, denominators, leakage, and aggregate privacy."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from evaluate import demo_rows, evaluate, load_rows, score_trials
from iris import combine_rounds, distance, extract_gray
from PIL import Image


class TrialsTests(unittest.TestCase):
    def test_mask_and_rotation(self):
        code = extract_gray(next(demo_rows())[-1])[0]
        other = np.roll(code, 5, axis=1)
        third = code.copy()
        missing = np.flatnonzero(code[0])[:15]
        third[0, missing] = False
        third[1:, missing] = True
        fused, worst = combine_rounds([code, other, third])
        self.assertEqual(worst, 0)
        self.assertEqual(distance(fused, code), 0)
        self.assertFalse(fused[:, missing].any())
        inconsistent = code.copy()
        inconsistent[1:] = ~inconsistent[1:]
        with self.assertRaises(ValueError):
            combine_rounds([code, other, inconsistent])
        third[0, np.flatnonzero(third[0])[140:]] = False
        with self.assertRaisesRegex(ValueError, "共同可见"):
            combine_rounds([code, other, third])

    def test_denominators(self):
        refs = {
            ("A", "left"): 1,
            ("B", "left"): 2,
            ("C", "left"): None,
            ("D", "right"): 4,
        }
        probes = [("A", "left", 3), ("B", "left", 4), ("A", "left", None)]
        with patch("evaluate.distance", side_effect=[0.25, 0.25, 0.40, 0.45]):
            result = score_trials(refs, probes, 0.25)
        g = result["genuine"]
        i = result["impostor"]
        self.assertEqual(g["frr"], 2 / 3)
        self.assertEqual(i["far"], 1 / 3)
        self.assertEqual(g["fnmr"], 0.5)
        self.assertEqual(i["fmr"], 0.5)
        self.assertEqual(i["not_enrolled"], 3)
        self.assertEqual(g["rejected_no_score"], 1)
        self.assertEqual(i["attempts"], 6)

    def test_no_enrollment(self):
        r = score_trials({("A", "left"): None}, [("A", "left", None)], 0.25)
        self.assertIsNone(r["genuine"]["frr"])
        self.assertIsNone(r["impostor"]["far"])
        r = score_trials(
            {("A", "left"): 1, ("B", "left"): 1}, [("A", "left", None)], 0.25
        )
        self.assertEqual(r["genuine"]["frr"], 1)
        self.assertEqual(r["impostor"]["far"], 0)
        self.assertIsNone(r["impostor"]["fmr"])

    def test_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "table.csv"
            lines = ["subject,eye,session,role,file"]
            for n, (subject, side, session, role, gray) in enumerate(demo_rows()):
                path = root / f"sample-{n}.png"
                Image.fromarray(gray).save(path)
                lines.append(f"person-{subject},{side},{session},{role},{path.name}")
            data = "\n".join(lines)
            manifest.write_text(data, encoding="utf-8")
            results = evaluate(manifest, 0.25)
            self.assertEqual(results["reference_images_per_template"], 3)
            self.assertEqual(results["reference_failures"], 0)
            self.assertEqual(results["genuine"]["scored"], 6)
            self.assertEqual(results["impostor"]["scored"], 12)
            self.assertFalse(results["unlock_allowed"])
            self.assertNotIn("person-", json.dumps(results))
            self.assertNotIn("sample-", json.dumps(results))
            for before, after in (
                ("left,6,probe", "left,4,probe"),
                ("left,2,ref", "left,0,ref"),
                (lines[1], ""),
            ):
                manifest.write_text(data.replace(before, after), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_rows(manifest)

    def test_cancel(self):
        with self.assertRaises(InterruptedError):
            evaluate(None, 0.25, cancelled=lambda: True)


if __name__ == "__main__":
    unittest.main()
