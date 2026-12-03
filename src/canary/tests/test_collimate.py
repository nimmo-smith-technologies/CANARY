# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for web/collimate.py: the measurement job with a fake live camera (frames made from the slit model), a fake fit where the fit itself is not the point and the
real one (in its own process) once, rounds, the report and its saving. Skipped without numpy and scipy (use /usr/bin/python3 on a laptop).
Run from src/canary/tests:  python3 -m unittest test_collimate"""
import json
import os
import sys
import tempfile
import threading
import struct
import time
import unittest
import zlib

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

try:
    import numpy as np
    import scipy  # noqa: F401
    import slit_fresnel as sf
except ImportError:
    np = None

if np is not None:
    import collimation
    from web import collimate

LAM = 0.660e-3
PIXEL = 0.003


def slit_frame(z, pitch=2.0, level=60.0):
    """A 720 x 1280 frame of the two-slit pattern at distance z (the same in every row), uint8."""
    x = np.arange(1280) * PIXEL
    p = np.array([0.9, pitch, 0.6, 0.6, level, 0.0, 20.0, 0.02])
    row = sf.model(p, x, z, LAM, 2)
    return np.tile(np.clip(np.round(row), 0, 255).astype(np.uint8), (720, 1))


def tilted_frame(z, deg, pitch=2.0, level=60.0):
    """As slit_frame, with the pattern rotated `deg` degrees about the frame's centre (each row shifted sideways by tan(deg) pixels per row row)."""
    xs = np.arange(-400, 1680) * PIXEL
    p = np.array([0.9, pitch, 0.6, 0.6, level, 0.0, 20.0, 0.02])
    wide = sf.model(p, xs, z, LAM, 2)
    slope = np.tan(np.radians(deg))
    x = np.arange(1280)
    out = np.empty((720, 1280))
    for r in range(720):
        out[r] = np.interp(x - slope * (r - 360) + 400, np.arange(len(xs)), wide)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


class FakeLive:
    """The part of LiveCamera the service uses, handing out one new frame each time it is asked."""

    def __init__(self, frame, laser=True):
        self.frame_array = frame
        self.laser = laser
        self.state = "stopped"
        self.fid = 0
        self.started = []
        self.stopped = 0

    def start(self, cid, laser=False):
        self.started.append((cid, laser))
        self.state = "running"

    def stop(self, cid):
        self.stopped += 1
        self.state = "stopped"

    def status(self, cid=None):
        return {"state": self.state, "laser": self.laser and self.state == "running", "frame_id": self.fid, "error": None, "ended": None,
                "laser_settings": {"duty_percent": 60.0, "pulse_us": 0.2, "gain": 0}}

    def frame(self):
        self.fid += 1
        return self.fid, self.frame_array, 0.0


def fake_fit(request):
    p = request["profile"]
    n = len(p)
    return {"ok": True, "pitch_mm": 2.0 + 0.001 * request["z_mm"] / 100.0, "pitch_err_mm": 1e-4, "centres_mm": [0.9, 2.9], "widths_mm": [0.6, 0.6], "blur_mm": 0.02,
            "rms": 0.5, "noise": 0.4, "curve": [0.0] * n, "at_limit": False}


def with_preview(svc):
    """The service with measure() starting the live preview first (a measurement uses the running preview and stops it)."""
    orig = svc.measure

    def measure(*a, **k):
        svc.preview_start()
        return orig(*a, **k)
    svc.measure = measure
    return svc


def wait_for(svc, phases=("done", "error"), timeout=60.0):
    end = time.time() + timeout
    while time.time() < end:
        job = svc.status()["job"]
        if job and job["phase"] in phases:
            return job
        time.sleep(0.01)
    raise AssertionError("the job did not finish: {}".format(svc.status()["job"]))


@unittest.skipIf(np is None, "numpy or scipy not installed")
class CollimateServiceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.live = FakeLive(slit_frame(137.6))
        self.svc = collimate.CollimationService(self.live, defaults=lambda: {"pixel_um": 3.0, "wavelength_nm": 660.0}, fit_runner=fake_fit,
                                                reports_dir=self.dir.name, frames=6, poll_s=0.0)
        self.svc = with_preview(self.svc)

    def tearDown(self):
        self.dir.cleanup()

    def test_a_measurement_runs_the_camera_with_the_laser_and_stops_it(self):
        self.svc.measure(6, "0A")
        job = wait_for(self.svc)
        self.assertEqual(job["phase"], "done", job)
        self.assertTrue(self.live.started[0][1])                     # the laser was asked for
        self.assertEqual(self.live.stopped, 1)
        st = self.svc.status()
        m = st["measurements"][0]
        self.assertEqual((m["label"], m["z_mm"], m["frames"]), ("0A", 137.6, 6))
        self.assertEqual(len(m["profile"]), 320)
        self.assertEqual(len(m["curve"]), 320)
        self.assertAlmostEqual(m["step_mm"], 0.012)
        self.assertIsNone(st["report"])                              # one position is not a report

    def test_two_positions_make_a_report_and_a_round_keeps_the_nearest(self):
        for label in ("5B", "0A"):
            self.svc.measure(6, label)
            wait_for(self.svc)
        st = self.svc.status()
        rep = st["report"]
        self.assertEqual((rep["near"], rep["far"]), ("5B", "0A"))
        self.assertIn("advice", rep)
        self.svc.new_round()
        st = self.svc.status()
        self.assertEqual([m["label"] for m in st["measurements"]], ["5B"])
        self.assertTrue(st["measurements"][0]["carried"])
        self.assertEqual(st["round"], 1)
        self.assertEqual(len(st["history"]), 1)
        self.assertEqual(st["history"][0]["far"], "0A")
        self.assertIsNone(st["report"])

    def test_the_laser_being_off_is_reported_and_a_measurement_refused(self):
        self.live.laser = False
        self.svc.preview_start()
        self.assertFalse(self.svc.status()["preview"]["laser"])
        with self.assertRaises(ValueError):
            collimate.CollimationService.measure(self.svc, 6, "0A")
        self.svc.preview_stop()
        self.assertEqual(self.live.stopped, 1)

    def test_a_frame_without_a_pattern_is_refused_before_the_fit(self):
        calls = []
        self.svc.fit_runner = lambda req: calls.append(req) or fake_fit(req)
        self.live.frame_array = np.full((720, 1280), 40, np.uint8)
        self.svc.measure(6, "0A")
        job = wait_for(self.svc)
        self.assertEqual(job["phase"], "error")
        self.assertIn("no slit pattern", job["error"])
        self.assertEqual(calls, [])
        self.assertEqual(self.live.stopped, 1)

    def test_a_fit_that_leaves_the_pattern_unexplained_is_kept_but_left_out_of_the_report(self):
        good = fake_fit
        self.svc.fit_runner = lambda req: dict(good(req), rms=30.0) if req["z_mm"] > 100 else good(req)
        for label in ("5B", "0A"):
            self.svc.measure(6, label)
            wait_for(self.svc)
        st = self.svc.status()
        far = [m for m in st["measurements"] if m["label"] == "0A"][0]
        self.assertTrue(far["rejected"])
        self.assertIn("left out of the report", far["warnings"][0])
        self.assertIsNone(st["report"])                                # only one usable position is left
        self.svc.fit_runner = good
        self.svc.measure(6, "0A")                                      # measuring it again replaces the rejected one
        wait_for(self.svc)
        self.assertIsNotNone(self.svc.status()["report"])

    def test_a_second_measurement_is_refused_while_one_runs(self):
        gate = threading.Event()
        self.svc.fit_runner = lambda req: gate.wait(10) and fake_fit(req)
        self.svc.measure(6, "0A")
        wait_for(self.svc, ("fitting",))
        with self.assertRaises(collimate.CollimateBusy):
            self.svc.measure(6, "5B")
        with self.assertRaises(collimate.CollimateBusy):
            self.svc.reset()
        gate.set()
        wait_for(self.svc)

    def test_changing_the_spacing_starts_again(self):
        self.svc.measure(6, "0A")
        wait_for(self.svc)
        self.svc.measure(5, "0A")
        wait_for(self.svc)
        st = self.svc.status()
        self.assertEqual(st["spacing"], 5)
        self.assertEqual([(m["label"], round(m["z_mm"], 1)) for m in st["measurements"]], [("0A", 114.1)])

    def test_a_position_that_does_not_exist_is_refused(self):
        with self.assertRaises(ValueError):
            self.svc.measure(6, "6A")
        with self.assertRaises(ValueError):
            self.svc.measure(6, "0A", frames=2)

    def test_a_report_is_saved_and_listed(self):
        with self.assertRaises(ValueError):
            self.svc.save()
        for label in ("5B", "0A"):
            self.svc.measure(6, label)
            wait_for(self.svc)
        name = self.svc.save("collimator 7")
        self.assertEqual(self.svc.reports(), [name])
        with open(self.svc.report_path(name)) as f:
            doc = json.load(f)
        self.assertEqual(doc["note"], "collimator 7")
        self.assertEqual(doc["report"]["far"], "0A")
        self.assertEqual(len(doc["measurements"]), 2)
        with self.assertRaises(FileNotFoundError):
            self.svc.report_path("../settings.json")

    def test_cancelling_stops_the_camera(self):
        self.svc.frames = 100000
        self.svc.measure(6, "0A", frames=100)
        self.live.frame_array = slit_frame(137.6)
        self.svc.cancel()
        job = wait_for(self.svc)
        self.assertEqual(job["phase"], "error")
        self.assertEqual(self.live.stopped, 1)

    def test_the_rotation_of_the_pattern_is_measured_and_removed(self):
        for deg in (-2.0, 0.0, 0.7, 1.5):
            frame = tilted_frame(137.6, deg).astype(np.float32)
            slope, corr = collimate.estimate_tilt(frame, np)
            self.assertAlmostEqual(np.degrees(np.arctan(slope)), deg, delta=0.05)
        frame = tilted_frame(137.6, 1.5).astype(np.float32)
        flat = collimate.deskew(frame, np.tan(np.radians(1.5)), np)
        smeared = frame[100:620].mean(axis=0)
        ref = slit_frame(137.6).astype(np.float32)[100:620].mean(axis=0)
        self.assertLess(np.abs(flat - ref)[60:-60].max(), 0.35 * np.abs(smeared - ref)[60:-60].max())

    def test_a_rotated_pattern_gives_its_angle_and_the_pitch_across_the_slits(self):
        self.live.frame_array = tilted_frame(137.6, 3.0)
        self.svc.measure(6, "0A")
        wait_for(self.svc)
        m = self.svc.status()["measurements"][0]
        self.assertAlmostEqual(m["tilt_deg"], 3.0, delta=0.1)
        self.assertAlmostEqual(m["pitch_mm"], m["pitch_x_mm"] * np.cos(np.radians(m["tilt_deg"])), places=9)
        self.assertTrue(any("rotated" in w for w in m["warnings"]))

    def test_a_frame_without_a_rotation_is_left_alone(self):
        self.svc.measure(6, "0A")
        wait_for(self.svc)
        m = self.svc.status()["measurements"][0]
        self.assertLess(abs(m["tilt_deg"]), 0.05)
        self.assertFalse(any("rotated" in w for w in m["warnings"]))

    def test_a_measurement_needs_the_running_preview_and_stops_it(self):
        orig = collimate.CollimationService.measure
        with self.assertRaises(ValueError) as ctx:
            orig(self.svc, 6, "0A")
        self.assertIn("live preview", str(ctx.exception))
        self.svc.preview_start()
        self.assertTrue(self.svc.status()["preview"]["active"])
        orig(self.svc, 6, "0A")
        wait_for(self.svc)
        pv = self.svc.status()["preview"]
        self.assertFalse(pv["active"])
        self.assertIn("start it again", pv["message"])
        self.assertEqual(self.live.stopped, 1)
        self.assertEqual(len(self.svc.status()["measurements"]), 1)

    def test_the_live_preview_is_an_unstretched_png_with_the_slit_lines_and_the_rotation(self):
        self.live.frame_array = tilted_frame(137.6, 1.0)
        self.assertIsNone(self.svc.preview_png)
        self.svc.preview_start()
        for _ in range(3):
            pv = self.svc.status()["preview"]
        self.assertTrue(pv["active"])
        info = pv["frame"]
        self.assertEqual((info["width"], info["height"]), (640, 360))
        self.assertGreater(info["id"], 1)                               # a new frame each time the status is asked
        self.assertAlmostEqual(info["tilt_deg"], 1.0, delta=0.1)
        half = collimation.SLIT_PITCH_MM / 2.0 / (1280 * 0.003)                           # half the slits' spacing either side of the middle
        self.assertAlmostEqual(info["lines"][0], 0.5 - half, places=6)
        self.assertAlmostEqual(info["lines"][1], 0.5 + half, places=6)
        png = self.svc.preview_png
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (640, 360))
        i = png.index(b"IDAT")
        raw = zlib.decompress(png[i + 4:png.index(b"IEND") - 8])
        self.assertEqual(len(raw), 360 * 641)
        px = np.frombuffer(raw, np.uint8).reshape(360, 641)[:, 1:]
        ref = self.live.frame_array.astype(float).reshape(360, 2, 640, 2).mean(axis=(1, 3))
        self.assertLessEqual(float(np.abs(px - ref).max()), 0.51)                            # the camera's values as recorded: not stretched
        self.svc.preview_stop()
        self.assertEqual(self.live.stopped, 1)
        pv = self.svc.status()["preview"]
        self.assertFalse(pv["active"])
        self.assertIsNotNone(pv["frame"])                               # the last frame stays for the page

    def test_the_preview_is_refused_while_a_measurement_runs(self):
        gate = threading.Event()
        self.svc.fit_runner = lambda req: gate.wait(10) and fake_fit(req)
        self.svc.measure(6, "0A")
        wait_for(self.svc, ("fitting",))
        with self.assertRaises(collimate.CollimateBusy):
            self.svc.preview_start()
        with self.assertRaises(collimate.CollimateBusy):
            self.svc.preview_stop()
        gate.set()
        wait_for(self.svc)

    def test_the_real_fit_in_its_own_process_finds_the_pitch(self):
        svc = with_preview(collimate.CollimationService(self.live, defaults=lambda: {"pixel_um": 3.0, "wavelength_nm": 660.0}, reports_dir=self.dir.name, frames=5, poll_s=0.0))
        self.live.frame_array = slit_frame(137.6, pitch=2.04)
        svc.measure(6, "0A")
        job = wait_for(svc, timeout=300.0)
        self.assertEqual(job["phase"], "done", job)
        m = svc.status()["measurements"][0]
        self.assertAlmostEqual(m["pitch_mm"], 2.04, delta=0.004)
        self.assertEqual(m["warnings"], [])
        self.assertLess(m["rms"], 2.0)


if __name__ == "__main__":
    unittest.main()
