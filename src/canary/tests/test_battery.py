# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the low-battery monitor (issue #25). Run from src/canary:
    python3 -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import battery  # noqa: E402

SCALE = 0.805664062


class ConversionTests(unittest.TestCase):
    def test_counts_to_millivolts_with_the_nominal_divider(self):
        mv = battery.volts_from_counts(2572, SCALE, dict(battery.DEFAULTS))
        self.assertAlmostEqual(mv, 2572 * SCALE * 2, places=3)
        self.assertAlmostEqual(mv, 4144.3, places=1)

    def test_gain_and_offset_calibration(self):
        cfg = dict(battery.DEFAULTS, GAIN=0.98, OFFSET_MV=12.0)
        self.assertAlmostEqual(battery.volts_from_counts(2000, SCALE, cfg), 2000 * SCALE * 2 * 0.98 + 12.0, places=3)


class ConfigTests(unittest.TestCase):
    def load(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "battery.conf"
        p.write_text(text)
        warnings = []
        return battery.load_config(str(p), warn=warnings.append), warnings

    def test_missing_file_gives_defaults(self):
        cfg = battery.load_config("/nonexistent/battery.conf", warn=lambda m: None)
        self.assertEqual(cfg, battery.DEFAULTS)

    def test_values_are_read(self):
        cfg, w = self.load("# comment\nGAIN=0.987\nOFFSET_MV=-14.5\nSHUTDOWN_MV=3350\nDEBOUNCE_S=45\n")
        self.assertEqual((cfg["GAIN"], cfg["OFFSET_MV"], cfg["SHUTDOWN_MV"], cfg["DEBOUNCE_S"]), (0.987, -14.5, 3350, 45))
        self.assertEqual(w, [])

    def test_invalid_values_fall_back_with_a_warning(self):
        cfg, w = self.load("GAIN=abc\nSHUTDOWN_MV=100\nDEBOUNCE_S=0\n")
        self.assertEqual(cfg["GAIN"], 1.0)
        self.assertEqual(cfg["SHUTDOWN_MV"], 3300.0)
        self.assertEqual(cfg["DEBOUNCE_S"], 30.0)
        self.assertEqual(len(w), 3)

    def test_warning_level_must_be_above_shutdown_level(self):
        cfg, w = self.load("SHUTDOWN_MV=3600\nWARN_MV=3500\n")
        self.assertEqual((cfg["WARN_MV"], cfg["SHUTDOWN_MV"]), (3500.0, 3300.0))
        self.assertTrue(w)

    def test_shell_syntax_is_not_evaluated(self):
        cfg, w = self.load("GAIN=$(touch /tmp/pwned_battery_test)\n")
        self.assertEqual(cfg["GAIN"], 1.0)
        self.assertFalse(Path("/tmp/pwned_battery_test").exists())


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.m = battery.Monitor(dict(battery.DEFAULTS))  # shutdown 3300, warn 3500, debounce 30 s

    def test_no_action_when_healthy(self):
        for t in range(0, 100, 10):
            self.assertIsNone(self.m.update(t, 3900))

    def test_shutdown_only_after_the_debounce(self):
        self.assertEqual(self.m.update(0, 3250), "warn")
        for t in (10, 20, 29):
            self.assertIsNone(self.m.update(t, 3250))
        self.assertEqual(self.m.update(30, 3250), "shutdown")

    def test_a_brief_dip_does_not_shut_down(self):
        self.m.update(0, 3250)
        self.m.update(10, 3250)
        self.assertIsNone(self.m.update(20, 3400))   # recovered above the shutdown level
        self.assertIsNone(self.m.update(25, 3250))   # dips again: the timer restarts
        self.assertIsNone(self.m.update(50, 3250))
        self.assertEqual(self.m.update(55, 3250), "shutdown")

    def test_shutdown_is_requested_once(self):
        for t in range(0, 30, 10):
            self.m.update(t, 3200)
        self.assertEqual(self.m.update(30, 3200), "shutdown")
        for t in (40, 50, 60):
            self.assertIsNone(self.m.update(t, 3200))

    def test_warning_once_then_recovery_with_hysteresis(self):
        self.assertEqual(self.m.update(0, 3450), "warn")
        self.assertIsNone(self.m.update(10, 3440))
        self.assertIsNone(self.m.update(20, 3550))     # above WARN but inside the hysteresis band
        self.assertEqual(self.m.update(30, 3650), "recovered")
        self.assertEqual(self.m.update(40, 3450), "warn")

    def test_an_implausible_reading_is_a_sensor_fault_not_a_shutdown(self):
        self.assertEqual(self.m.update(0, 0), "fault")
        for t in range(10, 200, 10):
            self.assertIsNone(self.m.update(t, 0))     # no shutdown however long it lasts
        self.assertEqual(self.m.update(200, 3900), "fault-cleared")

    def test_a_fault_does_not_leave_a_stale_shutdown_timer(self):
        self.m.update(0, 3250)
        self.m.update(20, 3250)
        self.assertEqual(self.m.update(25, 0), "fault")
        self.assertEqual(self.m.update(30, 3250), "fault-cleared")
        self.assertIsNone(self.m.update(40, 3250))     # timer restarted at 40, not carried over from 0
        self.assertEqual(self.m.update(70, 3250), "shutdown")


class RunTests(unittest.TestCase):
    def run_loop(self, voltages, dry_run=False, poweroff_fails=0, loops=None):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        adc = Path(d.name)
        (adc / "in_voltage_scale").write_text(str(SCALE))
        clock = {"t": 0.0}
        seq = list(voltages)
        calls, lines = [], []

        def reader():
            v = seq.pop(0) if len(seq) > 1 else seq[0]
            if isinstance(v, Exception):
                raise v
            return v / (SCALE * 2)          # counts that read back as v mV

        def poweroff():
            calls.append(clock["t"])
            if len(calls) <= poweroff_fails:
                raise RuntimeError("authentication required")

        def sleep(s):
            clock["t"] += s

        battery.run(dict(battery.DEFAULTS), adc, dry_run=dry_run, clock=lambda: clock["t"], sleep=sleep,
                    poweroff=poweroff, reader=reader, out=lines.append, max_loops=loops or len(voltages) + 6)
        return calls, lines

    def test_powers_off_once_after_the_debounce(self):
        calls, lines = self.run_loop([3900, 3900] + [3250] * 10, loops=20)
        self.assertEqual(len(calls), 1)
        self.assertTrue(any("powering off" in l for l in lines))

    def test_dry_run_never_powers_off(self):
        calls, lines = self.run_loop([3250] * 10, dry_run=True, loops=12)
        self.assertEqual(calls, [])
        self.assertTrue(any("dry run" in l for l in lines))

    def test_a_failed_power_off_is_retried(self):
        calls, lines = self.run_loop([3250] * 10, poweroff_fails=1, loops=12)
        self.assertGreaterEqual(len(calls), 2)
        self.assertTrue(any("power-off failed" in l for l in lines))

    def test_a_failed_reading_is_survived(self):
        calls, lines = self.run_loop([3900, OSError("adc gone"), 3900], loops=6)
        self.assertEqual(calls, [])
        self.assertTrue(any("reading failed" in l for l in lines))

    def test_a_disconnected_sense_line_never_powers_off(self):
        calls, lines = self.run_loop([3900, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], loops=14)
        self.assertEqual(calls, [])
        self.assertEqual(sum("sense line fault" in l for l in lines), 1)

    def test_a_healthy_battery_never_powers_off(self):
        calls, lines = self.run_loop([3900] * 8, loops=10)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()


class CalibrationFitTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        import calibrate_battery_adc
        self.cal = calibrate_battery_adc

    def test_recovers_a_known_gain_and_offset(self):
        pts = [(x, 0.98 * x + 15.0) for x in (3000, 3300, 3600, 3900, 4200)]
        gain, offset, res = self.cal.fit_line(pts)
        self.assertAlmostEqual(gain, 0.98, places=6)
        self.assertAlmostEqual(offset, 15.0, places=4)
        self.assertTrue(all(abs(r) < 1e-6 for r in res))

    def test_residuals_show_a_poor_fit(self):
        pts = [(3000, 3010), (3300, 3290), (3600, 3640), (3900, 3880)]
        gain, offset, res = self.cal.fit_line(pts)
        self.assertGreater(max(abs(r) for r in res), 5)

    def test_needs_two_points_spanning_the_range(self):
        with self.assertRaises(ValueError):
            self.cal.fit_line([(3000, 3000)])
        with self.assertRaises(ValueError):
            self.cal.fit_line([(3000, 3000), (3100, 3100)])

    def test_config_update_keeps_other_lines(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "battery.conf"
        p.write_text("# note\nGAIN=1.0\nSHUTDOWN_MV=3350\n")
        self.cal.update_config(str(p), 0.98765, -12.34)
        text = p.read_text()
        self.assertIn("# note", text)
        self.assertIn("SHUTDOWN_MV=3350", text)
        self.assertIn("GAIN=0.98765", text)
        self.assertIn("OFFSET_MV=-12.3", text)
        self.assertEqual(text.count("GAIN="), 1)
