# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the analysis in tools/laser_sweeps.py (the sweeps themselves need the camera and the laser). Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

import laser_sweeps as sweeps  # noqa: E402

W, H = sweeps.W, sweeps.H


def frame_bytes(background=40, spot=None, spot_level=100, r=15):
    """A frame's file contents: 8 header bytes, W*H pixels at `background`, a square of `spot_level` at `spot` (x, y)."""
    px = bytearray([background]) * (W * H)
    if spot:
        for y in range(spot[1] - r, spot[1] + r + 1):
            px[y * W + spot[0] - r: y * W + spot[0] + r + 1] = bytes([spot_level]) * (2 * r + 1)
    return b"\x00" * 8 + bytes(px) + b"trailer"


def write_run(folder, levels, spot=(300, 200)):
    Path(folder).mkdir(parents=True)
    for i, lv in enumerate(levels):
        (Path(folder) / "frame_{:06d}.tiff".format(i)).write_bytes(frame_bytes(spot=spot, spot_level=lv))


class TestPatch(unittest.TestCase):
    def test_patch_has_the_right_size_and_position(self):
        px = bytearray(W * H)
        px[200 * W + 300] = 9
        vals = sweeps.patch_values(bytes(px), 300, 200, 2)
        self.assertEqual(len(vals), 25)
        self.assertEqual(sum(vals), 9)
        self.assertEqual(vals[2 * 5 + 2], 9)   # the centre of the 5 x 5 square


class TestAnalyseRun(unittest.TestCase):
    def test_signal_is_the_spot_patch_minus_the_background_patch(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "run", [90, 100, 100, 100, 100, 100, 100, 100], spot=(300, 200))
            r = sweeps.analyse_run(Path(d) / "run", spot=(300, 200), bg=(1000, 600), r=5, discard=2)
            self.assertAlmostEqual(r["spot"], 100.0)
            self.assertAlmostEqual(r["background"], 40.0)
            self.assertAlmostEqual(r["signal"], 60.0)
            self.assertAlmostEqual(r["spot_sd"], 0.0)
            self.assertAlmostEqual(r["pixel_noise"], 0.0)
            self.assertEqual(r["peak"], 100)
            self.assertEqual(r["frames"], 6)       # the first two frames are discarded

    def test_frame_to_frame_spread_of_the_spot(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "run", [90, 90, 100, 110, 100, 110, 90], spot=(300, 200))
            r = sweeps.analyse_run(Path(d) / "run", (300, 200), (1000, 600), r=5, discard=2)
            self.assertGreater(r["spot_sd"], 5.0)

    def test_a_run_with_no_frames_left_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "run", [100, 100], spot=(300, 200))
            self.assertIsNone(sweeps.analyse_run(Path(d) / "run", (300, 200), (1000, 600), r=5, discard=6))


class TestSweepTables(unittest.TestCase):
    def test_every_configuration_is_within_the_acquisition_limits(self):
        for name, rows in sweeps.SWEEPS.items():
            for label, gain, duty, pulse in rows:
                self.assertTrue(0 <= gain <= 100 and 0 <= duty <= sweeps.hardware.LASER_MAX_DUTY_PERCENT, (name, label))
                sweeps.hardware.check_laser_timing(3000.0, pulse)


if __name__ == "__main__":
    unittest.main()
