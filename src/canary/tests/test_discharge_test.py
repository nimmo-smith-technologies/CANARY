# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the discharge test tool's decisions (stop rules, log format, phases). Run from src/canary:
    python3 -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import discharge_test as dt  # noqa: E402


def feed(rules, temps, mv=3700.0, start=0.0, step=10.0):
    """Feeds temperatures one per `step` seconds; returns (index, reason) of the first stop, or None."""
    for i, t in enumerate(temps):
        reason = rules.update(start + i * step, t, mv)
        if reason:
            return i, reason
    return None


class StopRuleTests(unittest.TestCase):
    def test_a_steady_temperature_never_stops(self):
        self.assertIsNone(feed(dt.StopRules(), [18.5] * 200))

    def test_absolute_limit(self):
        self.assertIn("at or above 45", feed(dt.StopRules(), [20.0] * 10 + [45.0])[1])

    def test_rise_above_the_baseline(self):
        r = dt.StopRules(rate_c=99.0)
        temps = [18.0] * 10 + [19.0, 20.0, 21.0, 22.0, 23.0]
        i, reason = feed(r, temps)
        self.assertEqual(temps[i], 23.0)
        self.assertIn("above the baseline 18.00", reason)

    def test_fast_rise_within_the_window(self):
        r = dt.StopRules(rise_c=99.0)
        i, reason = feed(r, [18.0] * 5 + [19.0, 20.0, 21.2])
        self.assertIn("within 600 s", reason)

    def test_a_slow_drift_inside_the_limits_does_not_stop(self):
        # 0.002 C per 10 s is 0.12 C per 10 minutes, and 1.2 C over the 100 minutes, inside both limits
        self.assertIsNone(feed(dt.StopRules(), [18.0 + 0.002 * i for i in range(600)]))

    def test_unreadable_sensor(self):
        r = dt.StopRules(blind_s=90)
        self.assertIsNone(r.update(0.0, None, 3700.0))
        self.assertIsNone(r.update(60.0, None, 3700.0))
        self.assertIn("unreadable", r.update(95.0, None, 3700.0))

    def test_a_reading_clears_the_unreadable_timer(self):
        r = dt.StopRules(blind_s=90)
        r.update(0.0, None, 3700.0)
        r.update(80.0, 18.0, 3700.0)
        self.assertIsNone(r.update(150.0, None, 3700.0))

    def test_battery_backstop(self):
        self.assertIn("below 3250", dt.StopRules().update(0.0, 18.0, 3200.0))
        self.assertIsNone(dt.StopRules().update(0.0, 18.0, 3260.0))


class LogTests(unittest.TestCase):
    def test_row_has_one_cell_per_column_and_rounds(self):
        row = dt.format_row({"utc": "2026-10-28T03:00:00Z", "phase": "cam", "battery_mv": 3712.4, "temp_c": 18.5678, "frames": 120})
        cells = row.split(",")
        self.assertEqual(len(cells), len(dt.COLUMNS))
        self.assertEqual(cells[dt.COLUMNS.index("battery_mv")], "3712")
        self.assertEqual(cells[dt.COLUMNS.index("temp_c")], "18.57")
        self.assertEqual(cells[dt.COLUMNS.index("pressure_dbar")], "")

    def test_unfinished_run_detection(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "log.csv"
            self.assertFalse(dt.previous_run_unfinished(p))
            p.write_text("utc,x\n# start 2026\n2026,1\n")
            self.assertTrue(dt.previous_run_unfinished(p))
            p.write_text("utc,x\n# start 2026\n2026,1\n# end 2026 10 frames\n")
            self.assertFalse(dt.previous_run_unfinished(p))


class PhaseTests(unittest.TestCase):
    def test_alternates_every_step(self):
        self.assertEqual([dt.phase_for(t, 20) for t in (0, 1199, 1200, 2399, 2400)], ["cam", "cam", "cam+cpu", "cam+cpu", "cam"])

    def test_no_steps(self):
        self.assertEqual(dt.phase_for(99999, 0), "cam")


if __name__ == "__main__":
    unittest.main()
