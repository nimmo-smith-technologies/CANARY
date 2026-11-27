"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The docked-sampling temperature guard (thermal.py): the decision, the settings file, and the guard's mean, hysteresis and latch.
Run from src/canary/tests:  python3 test_thermal.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import thermal  # noqa: E402

CFG = dict(thermal.DEFAULTS)


class DecideTests(unittest.TestCase):
    def d(self, board, mv, docked=True, applies=False, blocked=False):
        return thermal.decide(board, mv, docked, applies, blocked, CFG)

    def test_undocked_is_never_limited(self):
        self.assertEqual(self.d(50.0, 4000, docked=False)[:2], (False, False))

    def test_a_full_cell_is_not_limited(self):
        self.assertEqual(self.d(50.0, 4200)[:2], (False, False))
        self.assertEqual(self.d(50.0, 4150)[:2], (False, False))        # 4.15 V itself is not below the threshold

    def test_docked_below_4_15_v_the_board_stops_sampling_at_44(self):
        self.assertEqual(self.d(43.9, 4100)[:2], (True, False))
        self.assertEqual(self.d(44.0, 4100)[:2], (True, True))
        self.assertEqual(self.d(50.0, 4100)[:2], (True, True))

    def test_once_blocked_it_stays_blocked_until_the_board_is_below_41(self):
        self.assertEqual(self.d(42.0, 4100, applies=True, blocked=True)[:2], (True, True))
        self.assertEqual(self.d(41.0, 4100, applies=True, blocked=True)[:2], (True, True))
        self.assertEqual(self.d(40.9, 4100, applies=True, blocked=True)[:2], (True, False))

    def test_the_voltage_has_hysteresis(self):
        self.assertEqual(self.d(45.0, 4160, applies=False)[:2], (False, False))   # was not applying: 4.16 V is not below 4.15
        self.assertEqual(self.d(45.0, 4160, applies=True)[:2], (True, True))      # was applying: it applies until 4.17 V
        self.assertEqual(self.d(45.0, 4170, applies=True)[:2], (False, False))

    def test_a_full_cell_releases_a_block(self):
        self.assertEqual(self.d(45.0, 4200, applies=True, blocked=True)[:2], (False, False))

    def test_unreadable_readings_err_to_the_safe_side_for_the_cell_not_for_the_temperature(self):
        self.assertEqual(self.d(45.0, None)[:2], (True, True))          # the cell's state unknown: the limit applies
        applies, blocked, why = self.d(None, 4100)
        self.assertEqual((applies, blocked), (True, False))             # the temperature unknown: not limited, and said so
        self.assertIn("cannot be read", why)
        self.assertEqual(self.d(45.0, 4100, docked=None)[:2], (True, True))   # docked unknown: treated as docked


class ConfigTests(unittest.TestCase):
    def test_defaults_and_the_settings_file(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "thermal.conf"
            msgs = []
            self.assertEqual(thermal.load_config(str(p), warn=msgs.append), thermal.DEFAULTS)
            p.write_text("# mine\nSTOP_C=46\nRESUME_C=42\nAPPLY_BELOW_MV=oops\nMEAN_S=1000\n")
            cfg = thermal.load_config(str(p), warn=msgs.append)
            self.assertEqual((cfg["STOP_C"], cfg["RESUME_C"]), (46.0, 42.0))
            self.assertEqual((cfg["APPLY_BELOW_MV"], cfg["MEAN_S"]), (4150.0, 60.0))     # invalid or out of range: the default
            self.assertEqual(len(msgs), 2)
            p.write_text("STOP_C=40\nRESUME_C=42\n")                                      # resume must be below stop
            msgs.clear()
            cfg = thermal.load_config(str(p), warn=msgs.append)
            self.assertEqual((cfg["STOP_C"], cfg["RESUME_C"]), (44.0, 41.0))
            self.assertEqual(len(msgs), 1)

    def test_the_config_page_settings_override_the_file_and_are_checked_and_saved_with_the_rest(self):
        with tempfile.TemporaryDirectory() as t:
            conf, sp = str(Path(t) / "thermal.conf"), str(Path(t) / "settings.json")
            Path(conf).write_text("STOP_C=46\nRESUME_C=42\nMEAN_S=30\n")
            Path(sp).write_text(json.dumps({"autostart": {"enabled": True}}))
            clean = thermal.save_settings({"STOP_C": 43, "RESUME_C": 40, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200}, sp)
            self.assertEqual(clean["STOP_C"], 43.0)
            cfg = thermal.load_config(conf, warn=lambda m: None, settings_path=sp)
            self.assertEqual((cfg["STOP_C"], cfg["RESUME_C"], cfg["APPLY_BELOW_MV"], cfg["RELEASE_ABOVE_MV"]), (43.0, 40.0, 4100.0, 4200.0))
            self.assertEqual(cfg["MEAN_S"], 30.0)                                         # not a page setting: from the file
            self.assertEqual(json.loads(Path(sp).read_text())["autostart"], {"enabled": True})   # the other settings are kept
            for bad in ({}, {"STOP_C": 43, "RESUME_C": 43, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200},
                        {"STOP_C": 61, "RESUME_C": 40, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200},
                        {"STOP_C": 43, "RESUME_C": 40, "APPLY_BELOW_MV": 4200, "RELEASE_ABOVE_MV": 4100},
                        {"STOP_C": "43", "RESUME_C": 40, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200},
                        {"STOP_C": True, "RESUME_C": 40, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200}):
                with self.assertRaises(ValueError, msg=bad):
                    thermal.save_settings(bad, sp)

    def test_the_guard_reads_a_changed_setting_at_its_next_poll(self):
        with tempfile.TemporaryDirectory() as t:
            sp = str(Path(t) / "settings.json")
            src = lambda: thermal.load_config(str(Path(t) / "none.conf"), warn=lambda m: None, settings_path=sp)
            g = thermal.ThermalGuard(cfg=src(), cfg_source=src, read_board=lambda: 43.0, read_mv=lambda: 4000, read_dock=lambda: 1300,
                                     clock=lambda: 1000.0, state_file=None)
            self.assertFalse(g.poll_once()["blocked"])                                    # 43 C is below the default stop of 44
            thermal.save_settings({"STOP_C": 42, "RESUME_C": 40, "APPLY_BELOW_MV": 4150, "RELEASE_ABOVE_MV": 4170}, sp)
            self.assertTrue(g.poll_once()["blocked"])


class GuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state_file = str(Path(self._tmp.name) / "thermal.json")
        self.now, self.board, self.mv, self.counts = 1000.0, 30.0, 4100, 1300

    def tearDown(self):
        self._tmp.cleanup()

    def guard(self, **kw):
        kw.setdefault("state_file", self.state_file)
        return thermal.ThermalGuard(cfg=dict(CFG), read_board=lambda: self.board, read_mv=lambda: self.mv, read_dock=lambda: self.counts,
                                    clock=lambda: self.now, **kw)

    def test_it_blocks_at_44_and_unblocks_below_41_and_says_why(self):
        g = self.guard()
        self.assertFalse(g.poll_once()["blocked"])
        self.board = 44.25
        st = g.poll_once()
        self.assertTrue(st["blocked"])
        self.assertIn("44", st["reason"])
        self.assertEqual((st["docked"], st["applies"], st["battery_mv"], st["board_c"]), (True, True, 4100, 44.25))
        self.board = 42.0
        self.assertTrue(g.poll_once()["blocked"])
        self.board = 40.75
        self.assertFalse(g.poll_once()["blocked"])

    def test_the_battery_is_averaged_over_the_window_and_old_readings_drop_out(self):
        g = self.guard()
        self.board = 45.0
        self.mv = 4100
        g.poll_once()
        self.now += 30.0
        self.mv = 4300                                                  # a full-cell reading, but the mean of the window is still low
        st = g.poll_once()
        self.assertEqual(st["battery_mv"], 4200)
        self.assertFalse(st["blocked"])                                 # 4200 mV mean: the cell counts as full
        self.now += 100.0                                               # the first readings leave the window
        self.mv = 4100
        st = g.poll_once()
        self.assertEqual(st["battery_mv"], 4100)
        self.assertTrue(st["blocked"])

    def test_undocked_is_not_limited_and_an_unreadable_dock_is_treated_as_docked(self):
        g = self.guard()
        self.board = 50.0
        self.counts = 3
        self.assertFalse(g.poll_once()["blocked"])
        self.counts = None
        self.assertTrue(g.poll_once()["blocked"])

    def test_a_block_is_latched_for_other_processes_and_adopted_by_them(self):
        a = self.guard()
        self.board = 45.0
        a.poll_once()
        self.assertTrue(json.loads(Path(self.state_file).read_text())["blocked"])
        b = self.guard()                                                # a new process (the web interface) starts blocked
        self.board = 42.0                                               # between 41 and 44: only the latch keeps it blocked
        self.now += 1.0
        self.assertTrue(b.poll_once()["blocked"])
        self.board = 40.0
        self.now += 1.0
        self.assertFalse(b.poll_once()["blocked"])
        c = self.guard()                                                # the unblocking is latched too
        self.board = 42.0
        self.now += 1.0
        self.assertFalse(c.poll_once()["blocked"])

    def test_a_running_guard_adopts_a_newer_state_written_by_another_process(self):
        a = self.guard()
        a.poll_once()
        Path(self.state_file).write_text(json.dumps({"blocked": True, "applies": True, "updated_unix": self.now + 5.0}))
        self.board = 42.0
        self.now += 10.0
        self.assertTrue(a.poll_once()["blocked"])

    def test_it_reports_changes_through_the_event_callback(self):
        events = []
        g = self.guard(event=events.append)
        g.poll_once()
        self.board = 46.0
        g.poll_once()
        g.poll_once()
        self.assertEqual(len(events), 2)                                # the first state (applies) and the block; no repeats
        self.assertIn("thermal guard", events[-1])


class ReaderTests(unittest.TestCase):
    def test_the_rtc_temperature_is_decoded(self):
        class Bus:
            def __init__(self, path):
                pass

            def transfer(self, addr, write=b"", read=0):
                return bytes([25, 0x40])

            def close(self):
                pass

        self.assertEqual(thermal.read_board_c(Bus), 25.25)

        def broken(path):
            raise OSError("no bus")

        self.assertIsNone(thermal.read_board_c(broken))

    def test_the_dock_counts_and_the_battery_come_from_the_adc_files(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "in_voltage5_raw").write_text("1320\n")
            self.assertEqual(thermal.read_dock_counts(d), 1320)
            self.assertIsNone(thermal.read_dock_counts(d / "missing"))
            (d / "in_voltage_scale").write_text("0.44\n")
            (d / "in_voltage{}_raw".format(thermal.battery.CHANNEL)).write_text("4770\n")
            cfg = dict(thermal.battery.DEFAULTS)
            self.assertAlmostEqual(thermal.read_battery_mv(cfg, d), 4770 * 0.44 * 2.0, places=3)
            self.assertIsNone(thermal.read_battery_mv(cfg, d / "missing"))


if __name__ == "__main__":
    unittest.main()
