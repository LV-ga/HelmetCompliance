"""End-to-end detector test: run detect.py on a few frames of the demo clip
and check it produces a well-formed CSV. Needs the model + clip (offline).

Run:  ./.venv/bin/python -m unittest tests.test_pipeline
"""

import csv
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "models", "helmet.pt")
CLIP = os.path.join(ROOT, "data", "videos", "taiwan_crossing_720p.mp4")
HEADER = {"ts", "zone_id", "with_helmet", "without_helmet",
          "compliance", "state", "mean_conf"}


@unittest.skipUnless(os.path.exists(MODEL) and os.path.exists(CLIP),
                     "model or demo clip not present (run get_model.py)")
class TestPipeline(unittest.TestCase):
    def test_detect_writes_valid_csv(self):
        out_csv = os.path.join(tempfile.mkdtemp(), "events.csv")
        r = subprocess.run(
            [sys.executable, "detect.py", "--source", CLIP, "--no-cloud",
             "--no-show", "--max-frames", "60", "--csv", out_csv],
            cwd=ROOT, capture_output=True, text=True, timeout=240)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(out_csv))

        with open(out_csv) as f:
            rows = list(csv.DictReader(f))
        self.assertGreaterEqual(len(rows), 1)
        self.assertEqual(set(rows[0].keys()), HEADER)
        for row in rows:
            self.assertIn(row["state"], {"ok", "warn", "alert", "off"})
            self.assertGreaterEqual(float(row["compliance"]), 0.0)
            self.assertLessEqual(float(row["compliance"]), 1.0)


if __name__ == "__main__":
    unittest.main()
