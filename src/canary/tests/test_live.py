"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The live camera for the preview page (issue #40): the background average and its convergence check, the session
(one owner, the camera lock, the ways it ends), the live views, and the routes. Needs numpy and scipy, which the
board's image does not have; skipped where they are missing.
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import camera_lock  # noqa: E402
from hardware import HEIGHT, RAW_FRAME_BYTES, WIDTH  # noqa: E402
from web import capture, live, png, preview, server  # noqa: E402
from web.app import WebApp  # noqa: E402
from web.branding import Branding  # noqa: E402

HAVE_NUMPY = preview.available()
needs_numpy = unittest.skipUnless(HAVE_NUMPY, "numpy and scipy are not installed")


def noisy_frames(n, shape=(160, 256), mean=100.0, sigma=2.0, ramp=0.0, seed=1):
    import numpy as np
    rng = np.random.default_rng(seed)
    pattern = rng.normal(0, 8, shape)                      # fixed pattern, the same in every frame
    for k in range(n):
        yield np.clip(np.rint(mean + pattern + ramp * k + rng.normal(0, sigma, shape)), 0, 255).astype(np.uint8)


@needs_numpy
class BackgroundTests(unittest.TestCase):
    def record(self, frames, interval=2.0, target=10):
        bg = live.Background(target, interval)
        bg.start()
        for k, y in enumerate(frames):
            bg.offer(y, k * 0.2)        # the camera delivers a frame every 0.2 s
        return bg

    def test_ten_frames_are_taken_at_the_interval_then_recording_stops(self):
        frames = list(noisy_frames(120))
        bg = live.Background(10, 2.0)
        self.assertEqual(bg.status()["state"], "none")
        bg.offer(frames[0], 0.0)
        self.assertEqual(bg.status()["state"], "none")                       # not recording until asked
        bg.start()
        for k, y in enumerate(frames):
            bg.offer(y, k * 0.2)
            if k == 25:
                self.assertEqual(bg.status(), dict(bg.status(), state="recording", frames=3, target=10))
        st = bg.status()
        self.assertEqual((st["state"], st["frames"], st["stats"]["frames"]), ("done", 10, 10))
        self.assertEqual(st["stats"]["duration_s"], 18.0)                    # 10 frames, 9 intervals of 2 s
        bg.offer(frames[0], 99.0)                                            # more frames after it is done change nothing
        self.assertEqual(bg.status()["stats"]["frames"], 10)

    def test_the_mean_is_the_average_of_the_recorded_frames(self):
        import numpy as np
        frames = list(noisy_frames(100, sigma=1.0))
        bg = self.record(frames)
        taken = [frames[k] for k in range(0, 100, 10)]                        # every 2 s = every 10th frame
        mean, n = bg.mean()
        self.assertEqual(n, 10)
        self.assertLess(np.abs(mean - np.mean([f.astype(np.float64) for f in taken], axis=0)).max(), 1e-4)

    def test_there_is_no_background_to_use_while_recording_or_before(self):
        bg = live.Background(10, 2.0)
        self.assertIsNone(bg.mean())
        bg.start()
        bg.offer(next(noisy_frames(1)), 0.0)
        self.assertIsNone(bg.mean())

    def test_a_steady_scene_is_reported_stable_with_its_noise(self):
        st = self.record(noisy_frames(120, sigma=2.0))                        # no ramp
        s = st.status()["stats"]
        self.assertAlmostEqual(s["mean_level"], 100.0, delta=2.0)
        self.assertAlmostEqual(s["sigma_median"], 2.0, delta=0.25)
        self.assertAlmostEqual(s["sigma_mean"], s["sigma_median"] / 10 ** 0.5, places=6)
        self.assertTrue(s["stable"], s)
        self.assertEqual(s["verdict"][0][0], "ok")
        self.assertEqual(s["saturated_pct"], 0.0)
        self.assertLess(abs(s["brightness_change"]), 1.0)

    def test_light_that_changes_while_recording_is_reported(self):
        s = self.record(noisy_frames(120, sigma=0.5, ramp=0.02)).status()["stats"]      # 0.02 per camera frame: 1.8 over the 90 frames used
        self.assertFalse(s["stable"], s)
        self.assertEqual(s["verdict"][0][0], "warn")
        self.assertAlmostEqual(s["brightness_change"], 1.8, delta=0.3)
        self.assertGreater(s["brightness_change_pct"], 1.5)

    def test_a_uniform_brightness_step_is_not_hidden_by_the_noise_it_causes(self):
        import numpy as np
        frames = [(f.astype(np.int16) + (4 if k >= 50 else 0)).clip(0, 255).astype(np.uint8)       # light steps up 4 levels part way through
                  for k, f in enumerate(noisy_frames(120, sigma=1.5))]
        s = self.record(frames).status()["stats"]
        self.assertFalse(s["stable"], s)
        self.assertLess(s["sigma_median"], 1.8)                         # the noise is still the 1.5 of the camera, not the step
        self.assertGreater(s["brightness_change"], 1.5)
        self.assertIn("mean brightness changed", s["verdict"][0][1])

    def test_saturation_and_a_dark_scene_are_flagged(self):
        sat = self.record(noisy_frames(120, mean=252.0, sigma=0.5)).status()["stats"]
        self.assertGreater(sat["saturated_pct"], 50)
        self.assertTrue(any("saturated" in v[1] for v in sat["verdict"]))
        dark = self.record(noisy_frames(120, mean=3.0, sigma=0.5)).status()["stats"]
        self.assertTrue(any("very dark" in v[1] for v in dark["verdict"]))

    def test_a_new_recording_replaces_the_old_and_clear_removes_it(self):
        bg = self.record(noisy_frames(120))
        self.assertEqual(bg.status()["state"], "done")
        bg.start()
        self.assertEqual((bg.status()["state"], bg.status()["frames"]), ("recording", 0))
        self.assertIsNone(bg.mean())
        bg.reset()
        self.assertEqual(bg.status()["state"], "none")


class FakeHw:
    """The camera side of the hardware: YUYV frames at a short interval, and a record of what was done to it."""

    def __init__(self, interval=0.002, frames=None, camera=True, fail=None):
        import numpy as np
        self.calls = []
        self.interval = interval
        self.limit = frames
        self.sent = 0
        self.camera = camera
        self.fail = fail
        rng = np.random.default_rng(2)
        base = np.clip(rng.normal(120, 5, HEIGHT * WIDTH), 0, 255)
        self.y = [np.clip(base + rng.normal(0, 2, base.shape), 0, 255).astype(np.uint8).reshape(HEIGHT, WIDTH) for _ in range(4)]
        import types
        self.pru = types.SimpleNamespace(firmware=None, firmware_for_rate=lambda rate: "/fw/camera_trigger.out")
        self.frames = []
        for y in self.y:
            raw = bytearray(RAW_FRAME_BYTES)
            raw[0::2] = y.tobytes()
            raw[1::2] = b"\x80" * (WIDTH * HEIGHT)
            self.frames.append(bytes(raw))

    def _do(self, name):
        self.calls.append(name)
        if self.fail == name:
            raise RuntimeError(name + " failed")

    def boost_on(self): self._do("boost_on")
    def camera_setup(self): self._do("camera_setup")
    def triggers_start(self): self._do("triggers_start")
    def start_stream(self): self._do("start_stream")
    def stop_stream(self): self._do("stop_stream")
    def triggers_stop(self): self._do("triggers_stop")
    def boost_off(self): self._do("boost_off")
    def laser_set(self, percent): self.calls.append(("laser_set", percent))

    def wait_camera(self, timeout):
        self.calls.append("wait_camera")
        return self.camera

    def read_frame(self, timeout):
        if self.limit is not None and self.sent >= self.limit:
            time.sleep(min(timeout, 0.01))
            return None
        time.sleep(self.interval)
        self.sent += 1
        return self.frames[self.sent % 4]


def wait_until(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class Settle:
    def __init__(self):
        self.waited = self.marked = 0

    def wait(self):
        self.waited += 1

    def mark(self):
        self.marked += 1


@needs_numpy
class SessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.lock = str(Path(self._tmp.name) / "camera.lock")
        self.hw = FakeHw()
        self.settle = Settle()
        self.opt = {"laser_duty": 45.0, "laser_pulse_us": 0.4, "gain": 7}      # the saved laser and camera settings
        self.cam = live.LiveCamera(lambda: self.hw, self.lock, settle=self.settle, settings=lambda: dict(self.opt))

    def tearDown(self):
        self.cam._stop.set()
        wait_until(lambda: self.cam.state == "stopped")
        self._tmp.cleanup()

    def running(self):
        self.cam.start("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["frames"] >= 3))

    def test_a_session_runs_delivers_frames_and_stops_cleanly(self):
        self.running()
        st = self.cam.status("aaaa1111")
        self.assertEqual((st["state"], st["owner"], st["active"]), ("running", True, True))
        self.assertGreater(st["fps"], 5)
        fid, frame, taken = self.cam.frame()
        self.assertEqual(frame.shape, (HEIGHT, WIDTH))
        self.assertTrue(any((frame == y[::-1, ::-1]).all() for y in self.hw.y))  # the Y of the YUYV frame, turned by 180 degrees (as seen from the camera end)
        self.assertTrue(camera_lock.is_held(self.lock))
        self.cam.stop("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertFalse(camera_lock.is_held(self.lock))
        self.assertEqual(self.hw.calls[:2], ["boost_on", "wait_camera"])
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertEqual((self.settle.waited, self.settle.marked), (1, 1))
        self.assertIsNone(self.cam.frame()[1])

    def test_the_laser_is_off_unless_asked_for(self):
        self.running()
        self.assertFalse(self.cam.status("aaaa1111")["laser"])
        self.assertFalse([c for c in self.hw.calls if isinstance(c, tuple)])           # no laser_set at all
        self.assertIsNone(self.hw.pru.firmware)

    def test_a_laser_session_uses_the_saved_settings_sets_the_current_after_the_triggers_and_zeroes_it_on_stopping(self):
        patched = []
        original = live.patch_laser_timing
        live.patch_laser_timing = lambda src, dst, off, pulse: patched.append((src, str(dst), off, pulse))
        self.addCleanup(setattr, live, "patch_laser_timing", original)
        import types
        self.hw.camera = types.SimpleNamespace(exposure_us=10000, gain=0)
        self.cam.start("aaaa1111", laser=True)
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["frames"] >= 3))
        st = self.cam.status("aaaa1111")
        self.assertTrue(st["laser"])
        self.opt["laser_duty"] = 10.0                         # a change while it runs applies from the next start, not now
        self.assertEqual(self.cam.status("aaaa1111")["laser_settings"], {"duty_percent": 45.0, "pulse_us": 0.4, "gain": 7})
        self.assertEqual(len(patched), 1)
        self.assertEqual((patched[0][0], patched[0][2], patched[0][3]), ("/fw/camera_trigger.out", live.LIVE_LASER_OFFSET_US, 0.4))
        self.assertEqual(self.hw.pru.firmware, patched[0][1])                           # the patched copy is what is loaded
        self.assertEqual(self.hw.camera.gain, 7)
        calls = [c for c in self.hw.calls]
        self.assertLess(calls.index("triggers_start"), calls.index(("laser_set", 45.0)))   # after the triggers
        self.assertLess(calls.index(("laser_set", 45.0)), calls.index("start_stream"))
        self.cam.stop("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])      # triggers_stop zeroes the current and parks the PRU
        self.assertFalse(self.cam.status("aaaa1111")["laser"])
        self.assertEqual(self.cam.status("aaaa1111")["laser_settings"]["duty_percent"], 10.0)   # idle: shows what is saved now

    def test_a_laser_current_of_zero_means_no_laser_even_when_asked(self):
        self.opt["laser_duty"] = 0.0
        self.cam.start("aaaa1111", laser=True)
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["frames"] >= 3))
        self.assertFalse(self.cam.status("aaaa1111")["laser"])
        self.assertFalse([c for c in self.hw.calls if isinstance(c, tuple)])

    def test_the_camera_runs_with_the_short_live_exposure(self):
        import types
        self.hw.camera = types.SimpleNamespace(exposure_us=10000)      # a camera that was made with the 10 ms default
        self.running()
        self.assertEqual(self.hw.camera.exposure_us, live.LIVE_EXPOSURE_US)
        self.assertLess(live.LIVE_EXPOSURE_US, 1000)

    def test_only_one_connection_has_the_camera(self):
        self.running()
        with self.assertRaises(live.LiveBusy):
            self.cam.start("bbbb2222")
        with self.assertRaises(live.LiveBusy):
            self.cam.stop("bbbb2222")
        with self.assertRaises(live.LiveBusy):
            self.cam.background_action("bbbb2222", "record")
        other = self.cam.status("bbbb2222")
        self.assertEqual((other["active"], other["owner"]), (True, False))
        self.cam.start("aaaa1111")                                               # the owner asking again is fine
        self.assertFalse(self.cam.is_owner("bbbb2222"))

    def test_an_acquisition_or_capture_holding_the_camera_refuses_the_session(self):
        with camera_lock.CameraLock("acquisition", self.lock):
            with self.assertRaises(camera_lock.CameraBusy):
                self.cam.start("aaaa1111")
        self.assertEqual(self.cam.state, "stopped")
        self.assertEqual(self.hw.calls, [])

    def test_a_bad_connection_id_is_refused(self):
        for cid in ("", "ab", "no spaces here", "x" * 40, None):
            with self.assertRaises(ValueError):
                self.cam.start(cid)

    def test_a_connection_that_goes_quiet_ends_the_session(self):
        self.cam.idle_s = 0.3
        self.running()
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertIn("no page was watching", self.cam.ended)
        self.assertFalse(camera_lock.is_held(self.lock))

    def test_the_owner_polling_keeps_it_alive(self):
        self.cam.idle_s = 0.3
        self.running()
        for _ in range(12):
            time.sleep(0.1)
            self.cam.status("aaaa1111")
        self.assertEqual(self.cam.state, "running")

    def test_a_low_battery_or_the_time_limit_ends_the_session(self):
        self.cam.battery = lambda: 3400
        with mock.patch.object(live, "BATTERY_CHECK_S", 0.0):
            self.cam.start("aaaa1111")
            self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertIn("battery is low", self.cam.ended)
        self.cam.battery = None
        self.cam.max_s = 0.2
        self.cam.start("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertIn("time limit", self.cam.ended)

    def test_a_camera_that_stops_delivering_ends_the_session_and_is_switched_off(self):
        self.hw.limit = 3
        with mock.patch.object(live, "FRAME_TIMEOUT_S", 0.1):
            self.cam.start("aaaa1111")
            self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.assertIn("no frame arrived", self.cam.error)
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertFalse(camera_lock.is_held(self.lock))

    def test_a_camera_that_does_not_appear_or_fails_to_start_leaves_nothing_on(self):
        for hw in (FakeHw(camera=False), FakeHw(fail="camera_setup")):
            self.hw = hw
            self.cam.start("aaaa1111")
            self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
            self.assertTrue(self.cam.error)
            self.assertEqual(hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
            self.assertFalse(camera_lock.is_held(self.lock))

    def test_a_stop_is_noticed_within_the_poll_even_when_the_camera_has_gone_quiet(self):
        self.hw.limit = 3                                                        # frames stop arriving (a killed stream)
        with mock.patch.object(live, "FRAME_POLL_S", 0.05), mock.patch.object(live, "FRAME_TIMEOUT_S", 30.0):
            self.cam.start("aaaa1111")
            self.assertTrue(wait_until(lambda: self.cam.frame()[0] >= 3))
            started = time.time()
            self.cam.shutdown(timeout=3.0)
            self.assertLess(time.time() - started, 1.0)
        self.assertEqual(self.cam.state, "stopped")
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])

    def test_a_service_stop_switches_the_camera_off_and_releases_it(self):
        self.running()
        self.cam.shutdown()
        self.assertEqual(self.cam.state, "stopped")
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertFalse(camera_lock.is_held(self.lock))
        self.cam.shutdown()                                                          # and nothing to do when it is already off

    def test_the_background_is_recorded_when_asked_and_can_be_cleared(self):
        self.cam.background.interval_s = 0.0
        self.running()
        self.assertEqual(self.cam.status("aaaa1111")["background"]["state"], "none")
        self.cam.background_action("aaaa1111", "record")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["background"]["state"] == "done"))
        bg = self.cam.status("aaaa1111")["background"]
        self.assertEqual((bg["frames"], bg["stats"]["frames"]), (10, 10))
        self.cam.background_action("aaaa1111", "clear")
        self.assertEqual(self.cam.status("aaaa1111")["background"]["state"], "none")
        with self.assertRaises(ValueError):
            self.cam.background_action("aaaa1111", "explode")


@needs_numpy
class RecordingTests(unittest.TestCase):
    """Recording the live camera's frames to a run of the data store."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.lock = str(base / "camera.lock")
        self.root = base / "data"
        self.root.mkdir()
        self.hw = FakeHw(interval=0.01)
        self.free = 50 * 2 ** 30
        self.reads = 0

        class Reader:
            def read(inner):
                self.reads += 1
                return 12.345, 21.5

        self.ctx = {"system_id": "CNY-TEST", "aux": "refractive_index=1.33;station_id=A1;", "sensor_reader": Reader()}
        self.cam = live.LiveCamera(lambda: self.hw, self.lock, settle=Settle(), settings=lambda: {"laser_duty": 0.0, "laser_pulse_us": 0.2, "gain": 3},
                                   record_root=lambda: self.root, record_context=lambda: self.ctx, disk_free=lambda path: self.free,
                                   min_free_bytes=2 ** 30)

    def tearDown(self):
        self.cam._stop.set()
        wait_until(lambda: self.cam.state == "stopped")
        self._tmp.cleanup()

    def running(self):
        self.cam.start("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["state"] == "running" and self.cam.status("aaaa1111")["frames"] >= 2))

    def runs(self):
        return sorted(p for p in self.root.iterdir() if p.is_dir())

    def test_every_frame_is_written_to_a_new_run_with_the_acquisitions_metadata(self):
        import datastore
        from acquisition import frame_digest, HASH_FIELD
        self.running()
        self.assertEqual(self.cam.status("aaaa1111")["recording"], {"active": False})
        self.cam.record("aaaa1111", "start")
        st = self.cam.status("aaaa1111")
        self.assertTrue(st["recording"]["active"])
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["recording"]["frames"] >= 5))
        self.cam.record("aaaa1111", "stop")
        done = self.cam.status("aaaa1111")
        self.assertEqual(done["recording"], {"active": False})
        run = self.runs()
        self.assertEqual(len(run), 1)
        files = sorted(p for p in run[0].iterdir() if datastore.FRAME_RE.match(p.name))
        self.assertEqual(len(files), done["recorded"]["frames"])
        self.assertGreaterEqual(len(files), 5)
        self.assertEqual(done["recorded"]["run"], run[0].name)
        self.assertEqual([datastore.FRAME_RE.match(p.name).group(3) for p in files[:3]], ["000000", "000001", "000002"])
        desc = datastore.frame_description(files[0])
        for part in ("seq=0;", "rate_hz=5;", "laser_duty_pct=0;", "exposure_us=100;", "gain=3;", "pressure_dbar=12.345;", "temperature_c=21.500;",
                     "refractive_index=1.33;station_id=A1;", "system_id=CNY-TEST;", "orientation=rot180;", "source=live_record;"):
            self.assertIn(part, desc)
        body, _, digest = desc.rpartition(HASH_FIELD)
        raw = files[0].read_bytes()[8:8 + WIDTH * HEIGHT]
        self.assertEqual(digest, frame_digest(raw, body))
        self.assertTrue(any(raw == capture_y for capture_y in (bytes(f[-2::-2]) for f in self.hw.frames)))   # the pixels as the acquisition stores them
        log = (run[0] / datastore.EVENTS_NAME).read_text()
        self.assertIn("start: live camera", log)
        self.assertIn("system ID: CNY-TEST", log)
        self.assertIn("stop: {} frames".format(len(files)), log)

    def test_one_frame_in_n_is_written_when_asked_and_the_rate_says_so(self):
        import datastore
        self.running()
        for bad in (0, -1, 1001, 2.5, "3", True, None):
            with self.assertRaises(ValueError, msg=bad):
                self.cam.record("aaaa1111", "start", keep_every=bad)
        self.assertEqual(self.cam.status("aaaa1111")["recording"], {"active": False})
        self.cam.record("aaaa1111", "start", keep_every=3)
        self.assertEqual(self.cam.status("aaaa1111")["recording"]["keep_every"], 3)
        self.assertTrue(wait_until(lambda: self.cam._rec is not None and self.cam._rec["seen"] >= 10))
        rec = self.cam._rec
        self.cam.record("aaaa1111", "stop")
        run = self.runs()[0]
        files = sorted(p for p in run.iterdir() if datastore.FRAME_RE.match(p.name))
        self.assertEqual(len(files), (rec["seen"] + 2) // 3)                    # the first frame, then every third
        self.assertEqual([datastore.FRAME_RE.match(p.name).group(3) for p in files[:3]], ["000000", "000001", "000002"])
        self.assertIn("rate_hz=1.66667;", datastore.frame_description(files[0]))
        self.assertEqual(self.cam.status("aaaa1111")["recorded"]["keep_every"], 3)
        self.assertIn("every 3th frame", (run / datastore.EVENTS_NAME).read_text())

    def dark_frames(self, frac=0.12):
        """The fake camera's frames with a dark block covering `frac` of the image."""
        import numpy as np
        out = []
        for y in self.hw.y:
            y2 = y.copy()
            h = int(HEIGHT * frac ** 0.5)
            w = int(WIDTH * frac ** 0.5)
            y2[100:100 + h, 200:200 + w] = 25
            raw = bytearray(RAW_FRAME_BYTES)
            raw[0::2] = y2.tobytes()
            raw[1::2] = b"\x80" * (WIDTH * HEIGHT)
            out.append(bytes(raw))
        return out

    def test_auto_save_records_while_a_large_dark_object_is_in_shot_and_waits_for_the_view_to_clear(self):
        import datastore
        self.running()
        for bad in ({"area_pct": 0.1}, {"area_pct": 60}, {"area_pct": True}, {"area_pct": "3"}, {"frames": 0}, {"frames": 101}, {"frames": 2.5}, {"frames": True}):
            with self.assertRaises(ValueError, msg=bad):
                self.cam.auto_save("aaaa1111", "start", **bad)
        with self.assertRaises(live.LiveBusy):
            self.cam.auto_save("bbbb2222", "start")
        self.assertEqual(self.cam.status("aaaa1111")["auto"], {"armed": False})
        self.cam.auto_save("aaaa1111", "start", area_pct=5.0, frames=10)
        self.assertTrue(wait_until(lambda: self.cam._auto is not None and self.cam._auto.n > 15))      # the background is learned from the plain frames
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.cam.status("aaaa1111")["auto"]["state"], "watching")
        bright = self.hw.frames
        self.hw.frames = self.dark_frames()                                                           # a dark object enters ...
        self.assertTrue(wait_until(lambda: len(self.runs()) == 1 and self.cam.status("aaaa1111")["recording"].get("frames", 0) >= 25))     # ... and the run goes on well past 10 frames
        self.assertEqual(self.cam.status("aaaa1111")["auto"]["state"], "burst")
        self.hw.frames = bright                                                                       # it leaves: the run ends (a frame or two after)
        self.assertTrue(wait_until(lambda: not self.cam.status("aaaa1111")["recording"]["active"]))
        run = self.runs()[0]
        files = sorted(p for p in run.iterdir() if datastore.FRAME_RE.match(p.name))
        self.assertGreaterEqual(len(files), 25)
        self.assertIn("source=live_autosave;", datastore.frame_description(files[0]))
        self.assertIn("seq=0;", datastore.frame_description(files[0]))
        log = (run / datastore.EVENTS_NAME).read_text()
        self.assertIn("auto save: a large dark object entered the view", log)
        self.assertIn("the dark object left the view", log)
        st = self.cam.status("aaaa1111")
        self.assertEqual((st["auto"]["triggers"], st["auto"]["last_run"]), (1, run.name))
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["auto"]["state"] == "watching"))     # the view is clear: re-armed
        self.hw.frames = self.dark_frames()                                                           # the next object starts a second run
        self.assertTrue(wait_until(lambda: len(self.runs()) == 2 and self.cam.status("aaaa1111")["auto"]["triggers"] == 2))
        self.cam.auto_save("aaaa1111", "stop")
        self.assertEqual(self.cam.status("aaaa1111")["auto"], {"armed": False})

    def test_two_recordings_started_in_the_same_second_get_separate_runs(self):
        self.running()
        self.cam.wall = lambda: 1_700_000_000.0
        for _ in range(3):
            self.cam.record("aaaa1111", "start")
            self.cam.record("aaaa1111", "stop")
        self.assertEqual([p.name for p in self.runs()], ["20231114T221320", "20231114T221320_2", "20231114T221320_3"])

    def test_auto_save_writes_at_least_the_set_number_of_frames_even_if_the_object_leaves_at_once(self):
        import datastore
        self.running()
        self.cam.auto_save("aaaa1111", "start", area_pct=5.0, frames=12)
        self.assertTrue(wait_until(lambda: self.cam._auto is not None and self.cam._auto.n > 15))
        bright = self.hw.frames
        self.hw.frames = self.dark_frames()
        self.assertTrue(wait_until(lambda: len(self.runs()) == 1))
        self.hw.frames = bright                                                                       # gone after a frame or two
        self.assertTrue(wait_until(lambda: not self.cam.status("aaaa1111")["recording"]["active"] and self.cam.status("aaaa1111")["recorded"]))
        files = [p for p in self.runs()[0].iterdir() if datastore.FRAME_RE.match(p.name)]
        self.assertEqual(len(files), 12)

    def edge_frames(self):
        """The fake camera's frames with a dark band down the left edge (15 % of the image, none of it in the watched central region)."""
        out = []
        for y in self.hw.y:
            y2 = y.copy()
            y2[:, :200] = 25
            raw = bytearray(RAW_FRAME_BYTES)
            raw[0::2] = y2.tobytes()
            raw[1::2] = b"\x80" * (WIDTH * HEIGHT)
            out.append(bytes(raw))
        return out

    def test_auto_save_watches_only_the_central_two_thirds_and_reports_the_box(self):
        self.running()
        self.cam.auto_save("aaaa1111", "start", area_pct=5.0, frames=10)
        self.assertEqual(self.cam.status("aaaa1111")["auto"]["region"], [1 / 6, 1 / 6, 5 / 6, 5 / 6])
        self.assertTrue(wait_until(lambda: self.cam._auto is not None and self.cam._auto.n > 15))
        bright = self.hw.frames
        self.hw.frames = self.edge_frames()                                                           # an object clipped at the image's edge
        time.sleep(0.6)
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.cam.status("aaaa1111")["auto"]["dark_pct"], 0.0)
        self.hw.frames = self.dark_frames()                                                           # the object moves into the central region
        self.assertTrue(wait_until(lambda: len(self.runs()) == 1))
        self.hw.frames = bright

    def test_auto_save_ignores_an_object_smaller_than_the_set_area(self):
        self.running()
        self.cam.auto_save("aaaa1111", "start", area_pct=20.0, frames=5)
        self.assertTrue(wait_until(lambda: self.cam._auto is not None and self.cam._auto.n > 15))
        self.hw.frames = self.dark_frames(frac=0.06)
        time.sleep(0.6)
        self.assertEqual(self.runs(), [])
        self.assertGreater(self.cam.status("aaaa1111")["auto"]["dark_pct"], 4.0)

    def test_auto_save_does_not_start_while_a_recording_runs(self):
        self.running()
        self.cam.record("aaaa1111", "start")
        self.cam.auto_save("aaaa1111", "start", area_pct=5.0, frames=10)
        self.assertTrue(wait_until(lambda: self.cam._auto is not None and self.cam._auto.n > 15))
        self.hw.frames = self.dark_frames()
        time.sleep(0.5)
        self.assertEqual(len(self.runs()), 1)                                                          # only the manual recording's run

    def test_only_the_owner_can_record_and_a_bad_action_is_refused(self):
        self.running()
        with self.assertRaises(live.LiveBusy):
            self.cam.record("bbbb2222", "start")
        with self.assertRaises(ValueError):
            self.cam.record("aaaa1111", "pause")
        self.assertEqual(self.runs(), [])

    def test_stopping_the_camera_stops_the_recording_and_keeps_the_frames(self):
        self.running()
        self.cam.record("aaaa1111", "start")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["recording"]["frames"] >= 3))
        self.cam.stop("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        st = self.cam.status()
        self.assertEqual(st["recording"], {"active": False})
        self.assertGreaterEqual(st["recorded"]["frames"], 3)
        self.assertIn("the camera stopped", st["recorded"]["ended"])
        self.assertEqual(len([p for p in self.runs()[0].iterdir() if p.name.endswith(".tiff")]), st["recorded"]["frames"])

    def test_nothing_is_recorded_without_room(self):
        self.free = 2 ** 30 + 1000
        self.running()
        with self.assertRaises(ValueError):
            self.cam.record("aaaa1111", "start")
        self.assertEqual(self.runs(), [])

    def test_the_recording_stops_when_the_free_space_reaches_the_reserve_and_the_session_goes_on(self):
        self.running()
        self.cam.record("aaaa1111", "start")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["recording"]["frames"] >= 2))
        self.free = 2 ** 30 + 1000
        self.cam._rec["next_storage"] = 0.0
        self.assertTrue(wait_until(lambda: not self.cam.status("aaaa1111")["recording"]["active"]))
        self.assertIn("reserve", self.cam.status("aaaa1111")["recorded"]["ended"])
        self.assertEqual(self.cam.status("aaaa1111")["state"], "running")

    def test_a_failed_write_ends_the_recording_not_the_session(self):
        def broken(path, pixels, description):
            raise OSError(28, "No space left on device")
        self.cam.write_frame = broken
        self.running()
        self.cam.record("aaaa1111", "start")
        self.assertTrue(wait_until(lambda: not self.cam.status("aaaa1111")["recording"]["active"]))
        self.assertIn("failed", self.cam.status("aaaa1111")["recorded"]["ended"])
        self.assertEqual(self.cam.status("aaaa1111")["state"], "running")

    def test_a_second_start_while_recording_changes_nothing_and_a_new_session_forgets_the_last_recording(self):
        self.running()
        self.cam.record("aaaa1111", "start")
        self.cam.record("aaaa1111", "start")
        self.cam.record("aaaa1111", "stop")
        self.assertEqual(len(self.runs()), 1)
        self.assertIsNotNone(self.cam.status("aaaa1111")["recorded"])
        self.cam.stop("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        self.cam.start("aaaa1111")
        self.assertIsNone(self.cam.status("aaaa1111")["recorded"])


class FakeApp:
    def __init__(self, cam, data_root="/nonexistent"):
        self.live = cam
        self.data_root = data_root
        self.cap = None
        self.lock = None

    def acquiring(self):
        return camera_lock.describe_holder(self.lock) if camera_lock.is_held(self.lock) else None

    def latest(self):
        return self.cap


class LiveViewSetup:
    """A live session with the fake camera and a preview service on it (shared by the view tests and the saturation tests)."""

    def make_hw(self):
        return FakeHw()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.lock = str(Path(self._tmp.name) / "camera.lock")
        self.hw = self.make_hw()
        self.cam = live.LiveCamera(lambda: self.hw, self.lock, settle=Settle(), bg_interval_s=0.0)
        self.app = FakeApp(self.cam)
        self.app.lock = self.lock
        self.pv = preview.PreviewService(self.app, idle_s=3600)
        self.seq = 0
        self.cam.start("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.frame()[1] is not None))

    def tearDown(self):
        self.cam._stop.set()
        wait_until(lambda: self.cam.state == "stopped")
        if self.pv._timer is not None:
            self.pv._timer.cancel()
        self._tmp.cleanup()

    def ask(self, cid="aaaa1111", **kw):
        self.seq += 1
        q = {"src": "live", "z": "10", "x": "0", "y": "0", "w": str(WIDTH), "h": str(HEIGHT), "ds": "2", "seq": str(self.seq),
             "cid": cid}
        q.update({k: str(v) for k, v in kw.items()})
        return self.pv.render(q)


@needs_numpy
class LiveViewTests(LiveViewSetup, unittest.TestCase):
    def test_the_raw_view_is_the_cameras_own_pixels(self):
        import numpy as np
        from test_preview import decode_png
        data, d = self.ask(view="raw", ds=1, x=100, y=50, w=300, h=200, gamma=0.2, inv=1, clip=10)   # display settings do not apply
        w, h, pixels, text = decode_png(data)
        self.assertEqual((w, h), (300, 200))
        self.assertEqual((d["view"], d["lo"], d["hi"]), ("raw", 0.0, 255.0))
        fid, frame, _ = self.cam.frame()
        got = np.frombuffer(pixels, np.uint8).reshape(200, 300)
        self.assertTrue(any((got == y[::-1, ::-1][50:250, 100:400]).all() for y in self.hw.y))
        self.assertIn("view=raw", text)
        self.assertTrue(d["source"].startswith("live_"))

    def record_background(self):
        self.cam.background_action("aaaa1111", "record")
        self.assertTrue(wait_until(lambda: self.cam.status("aaaa1111")["background"]["state"] == "done"))

    def test_the_corrected_view_needs_a_recorded_background(self):
        with self.assertRaises(ValueError) as ctx:
            self.ask(view="corrected")
        self.assertIn("no background", str(ctx.exception))
        self.cam.background_action("aaaa1111", "record")
        self.assertIsNone(self.cam.background.mean())                       # not usable until all the frames are in
        self.record_background()

    def test_subtracting_the_background_leaves_noise_about_zero_and_dividing_leaves_about_one(self):
        import numpy as np
        from test_preview import decode_png
        self.record_background()
        for op, lo, hi in (("sub", -10.0, 10.0), ("div", 0.9, 1.1)):
            data, d = self.ask(view="corrected", bgop=op, ds=4, mode="static", lo=lo, hi=hi)
            w, h, pixels, _ = decode_png(data)
            self.assertEqual((w, h), (WIDTH // 4, HEIGHT // 4))
            vals = np.frombuffer(pixels, np.uint8)
            self.assertGreater(vals.mean(), 100, op)                       # the middle of the range, not at an end
            self.assertLess(vals.mean(), 155, op)
        with self.assertRaises(ValueError):
            self.ask(view="corrected", bgop="multiply")

    def test_the_reconstruction_can_use_the_background_or_not(self):
        from test_preview import decode_png
        self.record_background()
        results = {}
        for name, kw in (("sub", dict(bg=1, bgop="sub")), ("div", dict(bg=1, bgop="div")), ("none", dict(bg=0))):
            data, _ = self.ask(view="preview", ds=4, **kw)
            results[name] = decode_png(data)
            self.assertEqual(results[name][:2], (WIDTH // 4, HEIGHT // 4))
        self.assertNotEqual(results["sub"][2], results["none"][2])
        self.assertNotEqual(results["sub"][2], results["div"][2])

    def test_another_connection_cannot_see_the_live_image(self):
        with self.assertRaises(live.LiveBusy):
            self.ask(cid="bbbb2222")

    def test_the_live_source_after_the_session_ends_is_refused_and_other_sources_are_not_while_it_runs(self):
        with self.assertRaises(preview.PreviewBusy):
            self.pv.render({"src": "capture", "seq": "1", "cid": "aaaa1111"})            # the camera is in use by the live view
        self.cam.stop("aaaa1111")
        self.assertTrue(wait_until(lambda: self.cam.state == "stopped"))
        with self.assertRaises(live.LiveBusy):
            self.ask()

    def test_the_view_must_be_one_of_the_three(self):
        with self.assertRaises(ValueError):
            self.ask(view="sideways")


@needs_numpy
class LiveServerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.hw = FakeHw()

        class Collector:
            battery = 4000

            def collect(self):
                return {"system_id": "canary-22e5", "time_unix": 1.0, "battery_mv": Collector.battery}

        self.grabber = capture.FrameGrabber(hw_factory=lambda: self.hw, lock_path=str(root / "camera.lock"), sleep=lambda s: None)

        self.app = WebApp(Collector(), self.grabber, Branding(root / "etc", [root / "branding"]), lock_path=str(root / "camera.lock"),
                          data_root=str(root / "data"), state_path=str(root / "state.json"), live_hw_factory=lambda: self.hw,
                          power_check=lambda: False, settings_path=str(root / "settings.json"))
        self.httpd = server.make_server(self.app, "127.0.0.1", 0, quiet=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=lambda: self.httpd.serve_forever(poll_interval=0.02), daemon=True).start()

    def tearDown(self):
        self.app.live._stop.set()
        wait_until(lambda: self.app.live.state == "stopped")
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.app.preview._timer is not None:
            self.app.preview._timer.cancel()
        self._tmp.cleanup()

    def call(self, path, body=None, headers=None):
        hdrs = {"X-CANARY": "1", "Content-Type": "application/json"} if headers is None else headers
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), method="POST" if body is not None else "GET",
                                     data=None if body is None else json.dumps(body).encode(), headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_only_a_true_laser_flag_switches_the_laser_on(self):
        original = live.patch_laser_timing
        live.patch_laser_timing = lambda *a: None
        self.addCleanup(setattr, live, "patch_laser_timing", original)
        for flag, expected in (("yes", False), (1, False), (True, True)):
            code, _, body = self.call("/api/preview/live/start", {"cid": "aaaa1111", "laser": flag})
            self.assertEqual((code, json.loads(body)["ok"]), (200, True))
            self.assertTrue(wait_until(lambda: self.app.live.frame()[1] is not None))
            self.assertEqual(json.loads(self.call("/api/preview/live/status?cid=aaaa1111")[2])["laser"], expected, flag)
            self.call("/api/preview/live/stop", {"cid": "aaaa1111"})
            self.assertTrue(wait_until(lambda: self.app.live.state == "stopped"))

    def test_start_status_image_stop_and_the_other_connection_is_told(self):
        self.assertEqual(self.call("/api/preview/live/start", {"cid": "aaaa1111"}, headers={})[0], 403)    # needs X-CANARY
        code, _, body = self.call("/api/preview/live/start", {"cid": "aaaa1111"})
        self.assertEqual((code, json.loads(body)["ok"]), (200, True))
        self.assertTrue(wait_until(lambda: self.app.live.frame()[1] is not None))
        code, _, body = self.call("/api/preview/live/start", {"cid": "bbbb2222"})
        self.assertEqual(code, 409)
        self.assertTrue(json.loads(body)["taken"])
        mine = json.loads(self.call("/api/preview/live/status?cid=aaaa1111")[2])
        theirs = json.loads(self.call("/api/preview/live/status?cid=bbbb2222")[2])
        self.assertEqual((mine["owner"], theirs["owner"], theirs["active"]), (True, False, True))
        info = json.loads(self.call("/api/preview/info?cid=bbbb2222")[2])
        self.assertTrue(info["live"]["active"] and not info["live"]["owner"])
        q = "src=live&view=raw&w=%d&h=%d&ds=4&seq=1&cid=%%s" % (WIDTH, HEIGHT)
        code, headers, body = self.call("/api/preview/plane.png?" + q % "aaaa1111")
        self.assertEqual((code, headers["X-View"]), (200, "raw"))
        self.assertGreater(int(headers["X-Frame"]), 0)
        self.assertEqual(self.call("/api/preview/plane.png?" + (q % "bbbb2222").replace("seq=1", "seq=2"))[0], 409)
        code, _, body = self.call("/api/preview/live/background", {"cid": "aaaa1111", "action": "record"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["live"]["background"]["state"], "recording")
        self.assertEqual(self.call("/api/preview/live/background", {"cid": "aaaa1111", "action": "bogus"})[0], 400)
        self.assertEqual(self.call("/api/preview/live/stop", {"cid": "bbbb2222"})[0], 409)
        self.assertEqual(self.call("/api/preview/live/stop", {"cid": "aaaa1111"})[0], 200)
        self.assertTrue(wait_until(lambda: self.app.live.state == "stopped"))
        self.assertFalse(json.loads(self.call("/api/preview/live/status?cid=bbbb2222")[2])["active"])

    def test_recording_through_the_route_writes_a_run_in_the_data_store(self):
        self.assertEqual(self.call("/api/preview/live/record", {"cid": "aaaa1111", "action": "start"}, headers={})[0], 403)    # needs X-CANARY
        self.assertEqual(self.call("/api/preview/live/record", {"cid": "aaaa1111", "action": "start"})[0], 409)                # no camera yet
        self.call("/api/preview/live/start", {"cid": "aaaa1111"})
        self.assertTrue(wait_until(lambda: self.app.live.state == "running" and self.app.live.frame()[1] is not None))
        self.assertEqual(self.call("/api/preview/live/record", {"cid": "bbbb2222", "action": "start"})[0], 409)                # not the owner
        self.assertEqual(self.call("/api/preview/live/record", {"cid": "aaaa1111", "action": "bogus"})[0], 400)
        code, _, body = self.call("/api/preview/live/record", {"cid": "aaaa1111", "action": "start"})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["live"]["recording"]["active"])
        self.assertTrue(wait_until(lambda: self.app.live.status("aaaa1111")["recording"]["frames"] >= 3))
        code, _, body = self.call("/api/preview/live/record", {"cid": "aaaa1111", "action": "stop"})
        live_st = json.loads(body)["live"]
        self.assertEqual((code, live_st["recording"]["active"]), (200, False))
        run = live_st["recorded"]["run"]
        self.assertGreaterEqual(live_st["recorded"]["frames"], 3)
        self.assertEqual(len(list((Path(self.app.data_root) / run).glob("frame_*.tiff"))), live_st["recorded"]["frames"])

    def test_a_capture_is_refused_while_the_live_camera_runs(self):
        self.call("/api/preview/live/start", {"cid": "aaaa1111"})
        self.assertTrue(wait_until(lambda: self.app.live.frame()[1] is not None))
        req = urllib.request.Request("http://127.0.0.1:%d/api/capture" % self.port, method="POST", data=b"",
                                     headers={"X-CANARY": "1"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 409)

    def test_the_battery_is_read_through_the_status_collector_and_the_boost_timing_is_shared(self):
        self.assertEqual(self.app._battery_mv(), 4000)
        self.assertIs(self.app.live.settle, self.grabber.settle)


@needs_numpy
class LiveSaturationTests(LiveViewSetup, unittest.TestCase):
    """Every frame the camera gives has a few saturated pixels (a 6 x 6 square at level 225 and one pixel at 224): the raw view marks
    them 255, which the page draws red."""

    def make_hw(self):
        hw = FakeHw()
        y = hw.y[0].copy()
        y[100:106, 200:206] = 225
        y[300, 400] = 224
        y[301, 401] = 223                       # just under: not saturated
        hw.y = [y] * 4
        raw = bytearray(RAW_FRAME_BYTES)
        raw[0::2] = y.tobytes()
        raw[1::2] = b"\x80" * (WIDTH * HEIGHT)
        hw.frames = [bytes(raw)] * 4
        return hw

    def test_the_raw_view_marks_saturated_pixels_255_at_full_size(self):
        import numpy as np
        from test_preview import decode_png
        data, d = self.ask(view="raw", ds=1, x=0, y=0, w=WIDTH, h=HEIGHT)
        w, h, pixels, text = decode_png(data)
        got = np.frombuffer(pixels, np.uint8).reshape(h, w)
        y = self.hw.y[0][::-1, ::-1]                                   # the live frame is turned by 180 degrees
        self.assertEqual(int((y >= 224).sum()), 37)                    # 36 + 1: the pixel at 223 is not counted
        self.assertTrue(((got == 255) == (y >= 224)).all())
        self.assertTrue((got[y < 224] == y[y < 224]).all())            # everything else is the camera's own level

    def test_in_a_binned_view_a_block_with_a_saturated_pixel_is_marked(self):
        import numpy as np
        from test_preview import decode_png
        data, d = self.ask(view="raw", ds=4, x=0, y=0, w=WIDTH, h=HEIGHT)
        w, h, pixels, text = decode_png(data)
        got = np.frombuffer(pixels, np.uint8).reshape(h, w)
        y = self.hw.y[0][::-1, ::-1].astype(np.float32)
        blocks = y.reshape(HEIGHT // 4, 4, WIDTH // 4, 4).max(axis=(1, 3))
        self.assertTrue(((got == 255) == (blocks >= 224)).all())
        self.assertGreater(int((got == 255).sum()), 0)


if __name__ == "__main__":
    unittest.main()
