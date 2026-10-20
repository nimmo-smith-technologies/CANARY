# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the analysis in tools/laser_timing_scan.py (the scan itself needs the camera and the laser). Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

import laser_timing_scan as scan  # noqa: E402


def brightness(offset, pulse, start, length, dark=2.0, peak=100.0):
    """The frame brightness for a pulse [offset, offset + pulse] and an exposure window [start, start + length]."""
    overlap = max(0.0, min(offset + pulse, start + length) - max(offset, start))
    return dark + (peak - dark) * overlap / pulse


class TestEstimateWindow(unittest.TestCase):
    def test_recovers_the_window_start_and_length(self):
        offsets = [o * 2.0 for o in range(0, 400)]
        means = [brightness(o, 5.0, 300.0, 100.0) for o in offsets]
        est = scan.estimate_window(offsets, means, 5.0)
        self.assertAlmostEqual(est["rise50"], 297.5, delta=1.0)
        self.assertAlmostEqual(est["fall50"], 397.5, delta=1.0)
        self.assertAlmostEqual(est["start_us"], 300.0, delta=1.0)
        self.assertAlmostEqual(est["length_us"], 100.0, delta=1.0)

    def test_a_window_cut_off_by_the_scan_range_gives_only_the_rising_edge(self):
        offsets = [o * 2.0 for o in range(0, 160)]      # to 318 us: the window (300 to 400) has not ended
        means = [brightness(o, 5.0, 300.0, 100.0) for o in offsets]
        est = scan.estimate_window(offsets, means, 5.0)
        self.assertIsNotNone(est["start_us"])
        self.assertIsNone(est["fall50"])
        self.assertIsNone(est["length_us"])

    def test_no_signal_finds_nothing(self):
        est = scan.estimate_window([1, 2, 3, 4], [5.0, 5.0, 5.0, 5.0], 5.0)
        self.assertIsNone(est["start_us"])

    def test_missing_steps_are_skipped(self):
        offsets = list(range(0, 200, 2))
        means = [brightness(o, 5.0, 100.0, 40.0) for o in offsets]
        means[10] = None
        self.assertAlmostEqual(scan.estimate_window(offsets, means, 5.0)["start_us"], 100.0, delta=1.0)

    def test_the_given_dark_level_is_used(self):
        offsets = [o * 1.0 for o in range(0, 200)]
        means = [brightness(o, 5.0, 100.0, 40.0, dark=10.0) for o in offsets]
        self.assertEqual(scan.estimate_window(offsets, means, 5.0, dark=10.0)["dark"], 10.0)


class TestJitter(unittest.TestCase):
    def test_spread_on_a_slope_converts_to_microseconds(self):
        # dark 0, peak 100, pulse 5 us: 20 grey levels per microsecond; a spread of 10 levels on the slope is 0.5 us
        self.assertAlmostEqual(scan.estimate_jitter_us([0, 50, 100], [0.1, 10.0, 0.1], 5.0, 0.0, 100.0), 0.5)

    def test_without_a_step_on_a_slope_there_is_no_estimate(self):
        self.assertIsNone(scan.estimate_jitter_us([0, 100], [0.1, 0.1], 5.0, 0.0, 100.0))


class TestFrameMean(unittest.TestCase):
    def test_uses_the_brightness_bytes_of_a_yuyv_frame(self):
        self.assertEqual(scan.frame_mean(bytes([10, 128, 30, 128])), 20.0)


if __name__ == "__main__":
    unittest.main()
