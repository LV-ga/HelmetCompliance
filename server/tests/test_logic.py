"""Unit tests for the pure decision logic (no hardware, no cloud, no model).

Run:  ./.venv/bin/python -m unittest tests.test_logic
"""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from compliance import blur_boxes, classify_names, decide_state


class TestClassifyNames(unittest.TestCase):
    def test_spelling_variants(self):
        m = classify_names({
            0: "With helmet", 1: "  Without helmet", 2: "rider",
            3: "NOHelmet", 4: "Hardhat", 5: "no-helmet", 6: "motorcycle",
        })
        self.assertEqual(m[0], "helmet")
        self.assertEqual(m[1], "nohelmet")      # leading spaces handled
        self.assertEqual(m[2], "other")
        self.assertEqual(m[3], "nohelmet")
        self.assertEqual(m[4], "helmet")        # hard-hat counts as helmet
        self.assertEqual(m[5], "nohelmet")
        self.assertEqual(m[6], "other")


class TestDecideState(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(decide_state(None), "off")     # nothing detected
        self.assertEqual(decide_state(1.00), "ok")
        self.assertEqual(decide_state(0.90), "ok")      # boundary
        self.assertEqual(decide_state(0.89), "warn")
        self.assertEqual(decide_state(0.60), "warn")    # boundary
        self.assertEqual(decide_state(0.59), "alert")
        self.assertEqual(decide_state(0.00), "alert")

    def test_custom_thresholds(self):
        self.assertEqual(decide_state(0.80, ok_thr=0.75, warn_thr=0.50), "ok")
        self.assertEqual(decide_state(0.60, ok_thr=0.75, warn_thr=0.50), "warn")


class TestBlurBoxes(unittest.TestCase):
    def test_blur_reduces_detail_inside_only(self):
        rng = np.random.RandomState(0)
        frame = (rng.rand(100, 100, 3) * 255).astype("uint8")
        before_var = frame[20:60, 20:60].var()
        out = blur_boxes(frame.copy(), [(20, 20, 60, 60)])
        # blur lowers variance inside the box
        self.assertLess(out[20:60, 20:60].var(), before_var)
        # pixels outside the box are untouched
        self.assertTrue((out[0:10, 0:10] == frame[0:10, 0:10]).all())

    def test_out_of_bounds_box_is_clamped(self):
        frame = np.zeros((50, 50, 3), dtype="uint8")
        # should not raise even though the box exceeds the frame
        blur_boxes(frame, [(-10, -10, 999, 999)])


if __name__ == "__main__":
    unittest.main()
