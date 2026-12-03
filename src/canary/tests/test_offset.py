# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for web/offset.py: the two-position measurement with a fake live camera (frames made from the slit model) and a fake fit, the result and its warnings, keeping it, and
the real fit (in its own process) on patterns made at a known distance. Skipped without numpy and scipy (use /usr/bin/python3 on a laptop).
Run from src/canary/tests:  python3 -m unittest test_offset"""
import json
import os
import sys
import tempfile
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))
sys.path.insert(0, here)

try:
    import numpy as np
    import scipy  # noqa: F401
    import slit_fresnel as sf
except ImportError:
    np = None

if np is not None:
    from test_collimate import FakeLive, slit_frame, wait_for, LAM, PIXEL
    from web import offset

DEFAULTS = {"pixel_um": 3.0, "wavelength_nm": 660.0}


def fake_fit(request):
    n = len(request["near"])
    return {"ok": True, "offset_mm": 11.3, "err_mm": 1.3, "err_fit_mm": 0.2, "err_scale_mm": 1.28, "trials": [[o, 100.0 + (o - 11.3) ** 2] for o in range(4, 25)], "at_edge": False,
            "pitches_mm": [1.985, 1.986], "rms": [2.0, 2.1], "noise": [1.5, 1.5], "chi2_per_dof": 2.0, "trial_best": 11.0, "curves": [[0.0] * n, [0.0] * n],
            "centres_mm": [[0.9, 2.9], [0.9, 2.9]], "widths_mm": [[0.6, 0.6], [0.6, 0.6]]}


@unittest.skipIf(np is None, "numpy or scipy not installed")
class OffsetServiceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.settings = os.path.join(self.dir.name, "settings.json")
        self.gap = 50.0
        self.live = FakeLive(slit_frame(11.0))
        self.fit = fake_fit
        self.svc = offset.OffsetService(self.live, defaults=lambda: DEFAULTS, aux=lambda: {"path_length_mm": self.gap}, fit_runner=lambda r: self.fit(r),
                                        store=lambda *a: offset.auxdata.save_offset(*a, path=self.settings), forget=lambda: offset.auxdata.clear_offset(self.settings),
                                        current=lambda: offset.auxdata.load_offset(self.settings), reports_dir=self.dir.name, frames=6, poll_s=0.0)

    def tearDown(self):
        self.dir.cleanup()

    def measure(self, position):
        self.svc.preview_start()
        self.svc.measure(position)
        return wait_for(self.svc)

    def test_a_measurement_needs_the_preview_a_known_position_and_the_long_spine(self):
        with self.assertRaises(ValueError):
            self.svc.measure("moon")
        with self.assertRaises(ValueError):
            self.svc.measure("camera")                                  # no preview running
        self.gap = 25.0
        self.svc.preview_start()
        with self.assertRaises(ValueError) as cm:
            self.svc.measure("camera")
        self.assertIn("50 mm spine", str(cm.exception))
        self.assertEqual(self.svc.info()["gap_ok"], False)

    def test_one_position_is_kept_and_the_laser_stops_after_its_frames(self):
        job = self.measure("camera")
        self.assertEqual(job["phase"], "done")
        st = self.svc.status()
        self.assertEqual(list(st["positions"]), ["camera"])
        self.assertIsNone(st["result"])
        self.assertEqual(self.live.state, "stopped")
        self.assertEqual(st["positions"]["camera"]["frames"], 6)
        self.assertGreater(st["positions"]["camera"]["quality"]["contrast"], 5)

    def test_both_positions_give_a_result_that_measuring_one_again_refits(self):
        self.measure("camera")
        self.assertEqual(self.measure("laser")["phase"], "done")
        res = self.svc.status()["result"]
        self.assertEqual((res["offset_mm"], res["gap_mm"], res["path_length_mm"], res["warnings"]), (11.3, 47.0, 50.0, []))
        self.assertEqual(self.measure("camera")["phase"], "done")
        self.assertIsNotNone(self.svc.status()["result"])               # the new pattern with the laser window's: fitted again
        self.svc.reset()
        self.assertEqual((self.svc.status()["positions"], self.svc.status()["result"]), ({}, None))

    def test_warnings_for_an_offset_at_the_edge_a_poor_error_and_pitches_that_differ(self):
        def bad(request):
            return dict(fake_fit(request), at_edge=True, err_mm=None, pitches_mm=[1.95, 2.0], rms=[40.0, 2.0])
        self.fit = bad
        self.measure("camera")
        self.measure("laser")
        text = " | ".join(self.svc.status()["result"]["warnings"])
        for part in ("edge of the range", "not well determined", "does not match the fit well", "pitch fitted at the two windows"):
            self.assertIn(part, text)

    def test_a_failed_fit_is_reported_and_keeps_the_patterns(self):
        def broken(request):
            raise offset.MeasureFailed("the fit failed: nothing")
        self.fit = broken
        self.measure("camera")
        job = self.measure("laser")
        self.assertEqual(job["phase"], "error")
        self.assertEqual(len(self.svc.status()["positions"]), 2)

    def test_keeping_the_result_saves_the_offset_and_a_report(self):
        with self.assertRaises(ValueError):
            self.svc.apply()
        self.measure("camera")
        self.measure("laser")
        rec, name = self.svc.apply("test")
        self.assertEqual((rec["offset_mm"], rec["err_mm"], rec["path_length_mm"]), (11.3, 1.3, 50.0))
        self.assertEqual(offset.auxdata.load(self.settings)["offset_mm"], 11.3)
        self.assertEqual(self.svc.info()["current"]["offset_mm"], 11.3)
        with open(os.path.join(self.dir.name, name)) as f:
            doc = json.load(f)
        self.assertEqual((doc["note"], doc["offset"]["offset_mm"], sorted(doc["positions"])), ("test", 11.3, ["camera", "laser"]))
        self.assertEqual(self.svc.reports(), [name])
        self.svc.clear_saved()
        self.assertIsNone(self.svc.info()["current"])

    def test_the_exposure_advice_keeps_the_pulse_short(self):
        q = {"contrast": 100.0, "level_hi": 150.0, "saturated_pct": 0.0}
        self.assertEqual(offset.exposure_advice(q, 0.4, 60.0)["status"], "good")
        dim = offset.exposure_advice(dict(q, contrast=30.0, level_hi=60.0), 0.2, 30.0)         # 3.3 times the light wanted: the current first, to its ceiling (2x), then the pulse
        self.assertEqual((dim["status"], dim["duty_percent"], dim["pulse_us"]), ("dim", 60, 0.32))
        self.assertIn("the current first", dim["text"])
        dim = offset.exposure_advice(dict(q, contrast=30.0, level_hi=60.0), 0.2, 60.0)         # at the ceiling: the pulse alone
        self.assertEqual((dim["duty_percent"], dim["pulse_us"]), (60, 0.68))
        dim = offset.exposure_advice(dict(q, contrast=20.0, level_hi=45.0), 0.2, 20.0)         # five times, limited to four: 3x on the current (to 60), then the rest
        self.assertEqual((dim["duty_percent"], dim["pulse_us"]), (60, 0.28))
        bright = offset.exposure_advice(dict(q, level_hi=255.0, saturated_pct=4.0), 0.4, 60.0)  # the pulse first
        self.assertEqual((bright["status"], bright["duty_percent"], bright["pulse_us"]), ("bright", 60, 0.32))
        self.assertIn("saturated", bright["text"])
        bright = offset.exposure_advice(dict(q, level_hi=255.0, saturated_pct=4.0), 0.04, 60.0)  # already the shortest pulse: the current comes down
        self.assertEqual((bright["pulse_us"], bright["duty_percent"]), (0.04, 47))
        top = offset.exposure_advice(dict(q, contrast=10.0), 1.0, 60.0)
        self.assertEqual((top["status"], top["duty_percent"], top["pulse_us"]), ("dim", None, None))
        self.assertIn("already at their limits", top["text"])
        unknown = offset.exposure_advice(dict(q, contrast=10.0), None, None)
        self.assertEqual((unknown["duty_percent"], unknown["pulse_us"]), (None, None))
        slack = offset.exposure_advice(q, 0.8, 30.0)                                           # good, but the same light needs a shorter pulse at full current
        self.assertEqual((slack["status"], slack["duty_percent"], slack["pulse_us"]), ("good", 60, 0.4))
        self.assertIn("less blur", slack["text"])

    def test_each_measured_position_carries_its_exposure_advice_and_the_laser_settings(self):
        self.measure("camera")
        pos = self.svc.status()["positions"]["camera"]
        self.assertIn(pos["advice"]["status"], ("good", "dim", "bright"))
        self.assertIn("grey levels", pos["advice"]["text"])
        self.assertEqual(pos["advice"]["version"], offset.ADVICE_VERSION)
        self.assertEqual(pos["laser"], {"duty_percent": 60.0, "pulse_us": 0.2, "gain": 0})
        self.assertIn("level_hi", pos["quality"])
        info = self.svc.info()["advice"]
        self.assertEqual((info["version"], info["contrast_good"], info["duty_max_percent"]), (offset.ADVICE_VERSION, offset.CONTRAST_GOOD, 60.0))

    def test_no_pattern_in_the_frames_is_reported(self):
        self.live.frame_array = np.full((720, 1280), 20, np.uint8)
        job = self.measure("camera")
        self.assertEqual(job["phase"], "error")
        self.assertIn("no slit pattern", job["error"])


@unittest.skipIf(np is None, "numpy or scipy not installed")
class OffsetFitTest(unittest.TestCase):
    def test_the_real_fit_finds_the_offset_of_patterns_made_at_a_known_distance(self):
        """Noise-free patterns at 11.0 mm and 61.0 mm in their own process: the offset comes back within half a millimetre."""
        step = PIXEL * 4
        x = np.arange(320) * step
        p = np.array([0.9, 1.985, 0.65, 0.65, 70.0, 0.0, 20.0, 0.02])
        near, far = (sf.model(p, x, z, LAM, 2) for z in (11.0, 61.0))
        out = offset.run_fit({"near": [round(float(v), 3) for v in near], "far": [round(float(v), 3) for v in far], "pixel_mm": step, "wavelength_nm": 660.0,
                              "pitch_mm": 1.984, "gap_mm": 50.0, "range_mm": [8.0, 14.0], "step_mm": 1.0, "slits": 2}, timeout=600)
        self.assertAlmostEqual(out["offset_mm"], 11.0, delta=0.5)
        self.assertFalse(out["at_edge"])
        self.assertAlmostEqual(out["pitches_mm"][1], 1.985, delta=0.02)          # the far pattern fixes the pitch; the near one hardly does
        self.assertEqual(len(out["curves"][0]), 320)
        self.assertGreater(out["err_scale_mm"], 1.0)


if __name__ == "__main__":
    unittest.main()
