"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib
from unittest import mock
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_lock  # noqa: E402
from hardware import HEIGHT, RAW_FRAME_BYTES, WIDTH  # noqa: E402
from web import capture, png, server, status  # noqa: E402
import clock  # noqa: E402
from web.app import CaptureInProgress, WebApp  # noqa: E402
from web.branding import Branding  # noqa: E402


def decode_png(data):
    """(width, height, pixels, text chunks) of an 8-bit grayscale PNG; checks every CRC."""
    assert data[:8] == png.SIGNATURE
    pos, chunks = 8, {}
    while pos < len(data):
        n, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        crc = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        assert crc == zlib.crc32(tag + body) & 0xFFFFFFFF, tag
        chunks.setdefault(tag, []).append(body)
        pos += 12 + n
    w, h, depth, ctype = struct.unpack(">IIBB", chunks[b"IHDR"][0][:10])
    assert (depth, ctype) == (8, 0)
    raw = zlib.decompress(b"".join(chunks[b"IDAT"]))
    rows = []
    for y in range(h):
        line = raw[y * (w + 1):(y + 1) * (w + 1)]
        assert line[0] == 0
        rows.append(line[1:])
    return w, h, b"".join(rows), chunks.get(b"tEXt", [])


class PngTests(unittest.TestCase):
    def test_a_pixel_pitch_is_written_as_a_physical_size_chunk(self):
        data = png.encode_gray8(4, 2, bytes(8), pixel_um=3.0)
        pos, found = 8, None
        while pos < len(data):
            n, tag = struct.unpack(">I4s", data[pos:pos + 8])
            if tag == b"pHYs":
                found = struct.unpack(">IIB", data[pos + 8:pos + 8 + n])
            pos += 12 + n
        self.assertEqual(found, (333333, 333333, 1))                  # pixels per metre, unit: metre
        self.assertEqual(decode_png(data)[:3], (4, 2, bytes(8)))
        self.assertNotIn(b"pHYs", png.encode_gray8(4, 2, bytes(8)))

    def test_round_trip(self):
        pixels = bytes((x * 3 + y * 5) % 256 for y in range(7) for x in range(11))
        w, h, back, _ = decode_png(png.encode_gray8(11, 7, pixels))
        self.assertEqual((w, h, back), (11, 7, pixels))

    def test_description_is_stored(self):
        _, _, _, text = decode_png(png.encode_gray8(2, 2, bytes(4), description="system_id=canary-22e5"))
        self.assertEqual(text, [b"Description\x00system_id=canary-22e5"])

    def test_wrong_pixel_count_is_refused(self):
        with self.assertRaises(ValueError):
            png.encode_gray8(4, 4, bytes(15))


class FakeHw:
    def __init__(self, frames=2, camera=True, fail_at=None):
        self.calls = []
        self.frames = frames
        self.camera = camera
        self.fail_at = fail_at
        y = bytes((i * 7) % 256 for i in range(WIDTH * HEIGHT))
        frame = bytearray(RAW_FRAME_BYTES)
        frame[0::2] = y
        frame[1::2] = b"\x80" * (WIDTH * HEIGHT)
        self.y = y
        self.frame = bytes(frame)

    def _call(self, name):
        self.calls.append(name)
        if self.fail_at == name:
            raise RuntimeError(name + " failed")

    def boost_on(self): self._call("boost_on")
    def camera_setup(self): self._call("camera_setup")
    def triggers_start(self): self._call("triggers_start")
    def start_stream(self): self._call("start_stream")
    def stop_stream(self): self._call("stop_stream")
    def triggers_stop(self): self._call("triggers_stop")
    def boost_off(self): self._call("boost_off")

    def wait_camera(self, timeout):
        self.calls.append("wait_camera")
        return self.camera

    def read_frame(self, timeout):
        self.calls.append("read_frame")
        if self.frames <= 0:
            return None
        self.frames -= 1
        return self.frame


class FakeSensors:
    def read(self):
        return 10.132, 19.7


class GrabberTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.lock = Path(self._tmp.name) / "camera.lock"
        self.now = [1_800_000_000.0]
        self.slept = []

    def tearDown(self):
        self._tmp.cleanup()

    def grabber(self, hw, **kw):
        def sleep(s):
            self.slept.append(s)
            self.now[0] += s
        return capture.FrameGrabber(hw_factory=lambda: hw, sensor_reader=FakeSensors(),
                                    system_id_reader=lambda: ("canary-98038e9f22e5", None),
                                    lock_path=self.lock, clock=lambda: self.now[0], sleep=sleep, **kw)

    def test_a_grab_runs_the_camera_sequence_and_puts_everything_back(self):
        hw = FakeHw()
        cap = self.grabber(hw).grab()
        self.assertEqual(hw.calls, ["boost_on", "wait_camera", "camera_setup", "triggers_start", "start_stream",
                                    "read_frame", "read_frame", "stop_stream", "triggers_stop", "boost_off"])
        self.assertFalse(camera_lock.is_held(self.lock))
        self.assertEqual(cap.meta["system_id"], "canary-98038e9f22e5")
        self.assertEqual(cap.meta["laser"], "not enabled")
        self.assertEqual(cap.meta["pixel_um"], 3.0)

    def test_the_image_is_the_y_plane_and_carries_its_metadata(self):
        hw = FakeHw()
        cap = self.grabber(hw).grab()
        w, h, pixels, text = decode_png(cap.png)
        self.assertEqual((w, h), (WIDTH, HEIGHT))
        self.assertEqual(pixels, hw.y[::-1])        # rotated by 180 degrees: the stored image is as seen from the camera end
        desc = text[0].decode()
        self.assertIn("system_id=canary-98038e9f22e5", desc)
        self.assertIn("pressure_dbar=10.132", desc)
        self.assertIn("temperature_c=19.700", desc)
        self.assertIn("orientation=rot180", desc)
        self.assertIn("source=web_capture", desc)
        self.assertIn(";pixel_um=3;", desc)

    def test_everything_is_put_back_when_the_stream_fails(self):
        hw = FakeHw(fail_at="start_stream")
        with self.assertRaises(RuntimeError):
            self.grabber(hw).grab()
        self.assertEqual(hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertFalse(camera_lock.is_held(self.lock))

    def test_a_camera_that_does_not_appear_is_reported_and_the_boost_switched_off(self):
        hw = FakeHw(camera=False)
        with self.assertRaises(capture.CaptureError) as ctx:
            self.grabber(hw).grab()
        self.assertIn("did not appear", str(ctx.exception))
        self.assertEqual(hw.calls[-1], "boost_off")

    def test_no_frame_is_reported(self):
        hw = FakeHw(frames=0)
        with self.assertRaises(capture.CaptureError) as ctx:
            self.grabber(hw).grab()
        self.assertIn("no frame", str(ctx.exception))

    def test_a_busy_camera_is_refused_without_touching_the_hardware(self):
        hw = FakeHw()
        with camera_lock.CameraLock("acquisition", self.lock):
            with self.assertRaises(camera_lock.CameraBusy) as ctx:
                self.grabber(hw).grab()
        self.assertIn("acquisition", str(ctx.exception))
        self.assertEqual(hw.calls, [])

    def test_a_second_grab_waits_for_the_camera_supply_to_settle(self):
        g = self.grabber(FakeHw())
        g.grab()
        g.hw_factory = lambda: FakeHw()
        self.now[0] += 1.0  # only 1 s since the supply was switched off
        g.grab()
        self.assertEqual(len(self.slept), 1)
        self.assertAlmostEqual(self.slept[0], 2.0, places=1)


class StatusTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self.lock, self.state, self.sid = d / "lock", d / "state.json", d / "system-id"
        self.sid.write_text("canary-22e5\n")
        self.now = 1_800_000_000.0
        self.sensor_calls = 0

    def tearDown(self):
        self._tmp.cleanup()

    def collector(self, battery=(4100.0, None), wifi=None):
        outer = self

        class Sensors:
            def read(self_):
                outer.sensor_calls += 1
                return 10.1, 20.5

        class Battery:
            def read(self_):
                return battery

        return status.StatusCollector(sensor_reader=Sensors(), battery_reader=Battery(), lock_path=self.lock,
                                      state_path=self.state, data_dir=self._tmp.name,
                                      system_id_file=self.sid, clock=lambda: self.now,
                                      wifi_reader=lambda: wifi, hostname="canary-22e5")

    def test_idle_reads_the_sensors_live(self):
        st = self.collector(wifi={"ssid": "CANARY-22E5", "clients": 2}).collect()
        self.assertEqual(st["system_id"], "canary-22e5")
        self.assertEqual(st["battery_mv"], 4100)
        self.assertEqual(st["sensors"]["source"], "live")
        self.assertEqual(st["sensors"]["pressure_dbar"], 10.1)
        self.assertFalse(st["sensors"]["paused"])
        self.assertFalse(st["camera_busy"])
        self.assertFalse(st["acquisition"]["running"])
        self.assertEqual(st["wifi"]["clients"], 2)
        self.assertEqual(st["time_utc"], "2027-01-15T08:00:00Z")
        self.assertGreater(st["disk"]["total_mb"], 0)

    def test_while_acquiring_the_sensors_come_from_the_state_file_not_the_bus(self):
        self.state.write_text(json.dumps({"running": True, "frames": 40, "rate_hz": 5.0, "target_hz": 5.0,
                                          "recoveries": 0, "pressure_dbar": 9.9, "temperature_c": 18.2,
                                          "updated_unix": self.now - 1.0, "output_dir": "/x", "started_unix": 1}))
        with camera_lock.CameraLock("acquisition (pid 1)", self.lock):
            st = self.collector().collect()
        self.assertEqual(self.sensor_calls, 0)
        self.assertEqual(st["sensors"]["source"], "acquisition")
        self.assertEqual(st["sensors"]["pressure_dbar"], 9.9)
        self.assertFalse(st["sensors"]["paused"])
        self.assertTrue(st["camera_busy"])
        self.assertTrue(st["acquisition"]["running"])
        self.assertEqual(st["acquisition"]["frames"], 40)
        self.assertFalse(st["acquisition"]["stale"])

    def test_the_board_temperature_comes_from_the_rtc(self):
        class Rtc:
            def read(self_):
                return 31.25, None

        c = self.collector()
        c.rtc_reader = Rtc()
        st = c.collect()
        self.assertEqual(st["board_temp_c"], 31.25)
        self.assertIsNone(st["board_temp_error"])
        self.assertIsNone(self.collector().collect()["board_temp_c"])  # no reader: nothing shown

    def test_the_status_carries_the_temperature_guard_and_asks_it_at_most_every_10_s(self):
        class Guard:
            calls = 0

            def poll_once(self_):
                self_.calls += 1
                return {"blocked": True, "applies": True, "reason": "board 45.0 C is at or above 44 C while docked"}

        c = self.collector()
        self.assertIsNone(c.collect()["thermal"])                      # no guard: nothing
        g = Guard()
        c.thermal_guard = g
        self.assertTrue(c.collect()["thermal"]["blocked"])
        c.collect()
        self.assertEqual(g.calls, 1)                                   # cached
        self.now += 11.0
        c.collect()
        self.assertEqual(g.calls, 2)

    def test_an_old_state_file_is_flagged_stale(self):
        self.state.write_text(json.dumps({"running": True, "updated_unix": self.now - 60.0}))
        with camera_lock.CameraLock("acquisition", self.lock):
            st = self.collector().collect()
        self.assertTrue(st["acquisition"]["stale"])

    def test_a_held_lock_without_a_state_file_shows_the_holder_and_skips_the_sensors(self):
        with camera_lock.CameraLock("web capture", self.lock):
            st = self.collector().collect()
        self.assertEqual(self.sensor_calls, 0)
        self.assertTrue(st["camera_busy"])
        self.assertIn("web capture", st["acquisition"]["holder"])
        self.assertIsNone(st["sensors"]["pressure_dbar"])
        self.assertTrue(st["sensors"]["paused"])          # the page says the readings are not provided, not that they failed
        self.assertIsNone(st["sensors"]["error"])

    def test_a_stale_state_file_is_ignored_when_nothing_holds_the_lock(self):
        self.state.write_text(json.dumps({"running": True, "pressure_dbar": 1.0, "updated_unix": self.now}))
        st = self.collector().collect()
        self.assertFalse(st["acquisition"]["running"])
        self.assertEqual(st["sensors"]["source"], "live")

    def test_a_corrupt_state_file_is_ignored(self):
        self.state.write_text("{not json")
        with camera_lock.CameraLock("acquisition", self.lock):
            st = self.collector().collect()
        self.assertFalse(st["acquisition"]["running"])

    def test_a_failing_battery_and_a_missing_id_do_not_break_the_page(self):
        self.sid.unlink()
        st = self.collector(battery=(None, "ADC not found")).collect()
        self.assertIsNone(st["battery_mv"])
        self.assertEqual(st["battery_error"], "ADC not found")
        self.assertIsNone(st["system_id"])
        self.assertIn("cannot be read", st["system_id_problem"])

    def test_the_live_sensor_reading_is_cached_for_a_couple_of_seconds(self):
        c = self.collector()
        c.collect()
        c.collect()
        self.assertEqual(self.sensor_calls, 1)
        self.now += 2.5
        c.collect()
        self.assertEqual(self.sensor_calls, 2)

    def test_idle_capacity_uses_the_defaults_and_the_real_free_space(self):
        import storage
        st = self.collector().collect()
        c = st["capacity"]
        free = st["disk"]["free_bytes"]
        self.assertEqual(c["free_bytes"], free)
        self.assertEqual(c["reserve_bytes"], storage.DEFAULT_RESERVE_BYTES)
        self.assertEqual(c["frames"], max(0, free - storage.DEFAULT_RESERVE_BYTES) // storage.FRAME_BYTES_ESTIMATE)
        self.assertEqual(c["rate_hz"], storage.DEFAULT_RATE_HZ)
        self.assertFalse(c["running"])
        self.assertEqual([r["hz"] for r in c["rates"]], [5.0, 1.0, 0.5, 0.1])

    def test_capacity_while_acquiring_uses_the_runs_own_figures(self):
        self.state.write_text(json.dumps({
            "running": True, "updated_unix": self.now - 1.0, "frames": 10, "rate_hz": 1.0, "target_hz": 1.0,
            "free_bytes": 3_000_000_000, "reserve_bytes": 1_000_000_000, "frame_bytes": 1_000_000,
            "frames_remaining": 2000, "seconds_remaining": 2000.0}))
        with camera_lock.CameraLock("acquisition", self.lock):
            c = self.collector().collect()["capacity"]
        self.assertTrue(c["running"])
        self.assertEqual((c["frames"], c["seconds"], c["rate_hz"]), (2000, 2000.0, 1.0))
        self.assertEqual(c["frame_bytes"], 1_000_000)

    def test_there_is_no_capacity_when_the_disk_cannot_be_read(self):
        c = self.collector()
        c.data_dir = Path(self._tmp.name) / "no" / "such" / "dir"
        st = c.collect()
        self.assertIsNone(st["disk"])
        self.assertIsNone(st["capacity"])

    def test_a_failing_sensor_read_is_reported_not_raised(self):
        c = self.collector()
        c.sensor_reader = type("S", (), {"read": lambda self: (_ for _ in ()).throw(OSError("bus busy"))})()
        st = c.collect()
        self.assertEqual(st["sensors"]["error"], "bus busy")

    def test_wifi_is_parsed_from_iw_output(self):
        outputs = {"info": "Interface wlan0\n\tssid CANARY-22E5\n\ttype AP\n",
                   "station": "Station aa:bb (on wlan0)\nStation cc:dd (on wlan0)\n"}

        def runner(cmd, **kw):
            return type("R", (), {"stdout": outputs["station" if "station" in cmd else "info"]})()

        self.assertEqual(status.read_wifi(runner, iw="iw"), {"ssid": "CANARY-22E5", "clients": 2})
        self.assertIsNone(status.read_wifi(lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()), iw="iw"))

    def test_the_battery_reader_reports_a_missing_adc_and_caches(self):
        now = [100.0]
        r = status.BatteryReader(conf=str(Path(self._tmp.name) / "none.conf"), clock=lambda: now[0])
        with mock.patch.object(status.battery, "find_adc", side_effect=FileNotFoundError("battery ADC not found")):
            mv, err = r.read()
        self.assertIsNone(mv)
        self.assertIn("not found", err)
        r._cache = (now[0], 4000.0, None)
        self.assertEqual(r.read(), (4000.0, None))


class FakeGrabber:
    def __init__(self):
        self.error = None
        self.gate = None
        self.count = 0

    def grab(self):
        if self.gate:
            self.gate.wait(5)
        if self.error:
            raise self.error
        self.count += 1
        return capture.Capture(png.encode_gray8(2, 2, bytes(4)), {"captured_unix": 1.0, "n": self.count})


class FakeCollector:
    def collect(self):
        return {"system_id": "canary-22e5", "time_unix": 1.0}


BRAND_LOGO = ('<svg width="480" height="112" xmlns="http://www.w3.org/2000/svg">'
              '<svg x="30" y="24" width="64" height="64" viewBox="0 0 64 64"><circle r="3"/></svg></svg>')


class AppAndServerTests(unittest.TestCase):
    def setUp(self):
        self._btmp = tempfile.TemporaryDirectory()
        self.override = Path(self._btmp.name) / "etc"
        self.default = Path(self._btmp.name) / "branding"
        self.override.mkdir()
        self.default.mkdir()
        self.grabber = FakeGrabber()
        self.clock_calls, self.logs, self.clock_error = [], [], None
        self.lock = Path(self._btmp.name) / "camera.lock"

        def fake_set_clock(t):
            if self.clock_error:
                raise self.clock_error
            self.clock_calls.append(t)
            return {"system_before_unix": t - 120.0, "system_after_unix": t, "rtc_unix": t + 1,
                    "rtc_error": None, "oscillator_flag_cleared": True}

        self.data = Path(self._btmp.name) / "data"
        self.data.mkdir()
        self.state = Path(self._btmp.name) / "state.json"
        self.can_off, self.events = True, []
        self.systemctl_calls, self.installed, self.active_rate, self.systemctl_fail = [], True, None, None

        def fake_systemctl(*args):
            self.systemctl_calls.append(args)
            out = type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
            if args[0] == "cat":
                out.returncode = 0 if self.installed else 1
            elif args[0] == "is-active":
                out.stdout = "\n".join("active" if self.active_rate is not None and "@{:g}.".format(self.active_rate) in u else "inactive"
                                       for u in args[1:])
            elif args[0] in ("start", "stop") and self.systemctl_fail:
                out.returncode, out.stderr = 1, self.systemctl_fail
            elif args[0] == "start" and "@" in args[-1]:
                self.active_rate = float(args[-1].split("@")[1][:-len(".service")])
            elif args[0] == "stop":
                self.active_rate = None
            return out

        self.app = WebApp(FakeCollector(), self.grabber, Branding(self.override, [self.default]),
                          clock_setter=fake_set_clock, lock_path=str(self.lock), log=self.logs.append,
                          data_root=str(self.data), state_path=str(self.state),
                          power_check=lambda: self.can_off, poweroff=lambda: self.events.append("poweroff"), poweroff_delay=0.05,
                          systemctl=fake_systemctl, wifi_request=str(self.data / "wifi-request.json"),
                          settings_path=str(self.data / "settings.json"), autostart_marker=str(self.data / "autostart-done"),
                          autostart_delay=0.2, autostart_state_file=str(self.data / "autostart-state.json"))
        self.app.live.shutdown = lambda *a, **k: self.events.append("live stopped")
        self.httpd = server.make_server(self.app, "127.0.0.1", 0, quiet=True)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=lambda: self.httpd.serve_forever(poll_interval=0.02), daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self._btmp.cleanup()

    def req(self, path, method="GET", headers=None, data=None):
        hdrs = {"X-CANARY": "1"} if method in ("POST", "DELETE") and headers is None else (headers or {})
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), method=method,
                                   data=(b"" if data is None else data) if method == "POST" else None, headers=hdrs)
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_the_page_and_its_files_are_served(self):
        for path, ctype in (("/", "text/html"), ("/app.js", "text/javascript"), ("/style.css", "text/css"),
                            ("/common.js", "text/javascript"), ("/data", "text/html"), ("/data.js", "text/javascript"),
                            ("/config", "text/html"), ("/config.js", "text/javascript")):
            code, headers, body = self.req(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(ctype), path)
            self.assertGreater(len(body), 100)


    def test_sampling_is_not_started_while_the_temperature_guard_blocks_it(self):
        class Guard:
            blocked = True

            def poll_once(self_):
                return {"blocked": self_.blocked, "reason": "board 45.0 C is at or above 44 C while docked"}

        guard = Guard()
        self.app.thermal = guard
        code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": 5})
        self.assertEqual(code, 409)
        self.assertIn("sampling is not started: board 45.0 C", json.loads(out)["error"])
        self.assertFalse([c for c in self.systemctl_calls if c[0] == "start"])         # nothing was started
        guard.blocked = False
        self.assertEqual(self.post_json("/api/acquisition/start", {"rate_hz": 5})[0], 200)
        self.assertEqual(self.systemctl_calls[-1], ("start", "canary-acquisition@5.service"))

    def test_with_no_branding_files_there_is_no_logo_icon_or_notice(self):
        self.assertEqual(json.loads(self.req("/api/branding")[2]),
                         {"title": "CANARY", "notice": "", "logo": None, "favicon": False, "touch_icon": False})
        self.assertEqual(self.req("/logo.svg")[0], 404)
        self.assertEqual(self.req("/favicon.svg")[0], 404)
        self.assertEqual(self.req("/apple-touch-icon.png")[0], 404)

    def test_the_default_logo_notice_and_derived_icon_are_served(self):
        (self.default / "canary-logo.svg").write_text(BRAND_LOGO)
        (self.default / "notice.txt").write_text("# note\nCANARY is a trademark of Test Ltd.\n")
        d = json.loads(self.req("/api/branding")[2])
        self.assertEqual((d["logo"], d["favicon"], d["notice"]), ("default", True, "CANARY is a trademark of Test Ltd."))
        for path in ("/logo.svg", "/favicon.svg"):
            code, headers, body = self.req(path)
            self.assertEqual((code, headers["Content-Type"]), (200, "image/svg+xml"), path)
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(headers["Content-Security-Policy"], "sandbox")
            self.assertIn(b"<svg", body)
        self.assertEqual(self.req("/logo.svg")[2], BRAND_LOGO.encode())
        (self.default / "apple-touch-icon.png").write_bytes(b"\x89PNG home")
        for path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
            code, headers, body = self.req(path)
            self.assertEqual((code, headers["Content-Type"], body), (200, "image/png", b"\x89PNG home"), path)

    def test_a_builds_own_files_replace_the_defaults(self):
        (self.default / "canary-logo.svg").write_text(BRAND_LOGO)
        (self.default / "notice.txt").write_text("CANARY is a trademark of Test Ltd.\n")
        (self.override / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        (self.override / "brand.conf").write_text("TITLE=YourBrand Sampler\nNOTICE=YourBrand is a trademark of its owner.\n")
        d = json.loads(self.req("/api/branding")[2])
        self.assertEqual(d, {"title": "YourBrand Sampler", "notice": "YourBrand is a trademark of its owner.",
                             "logo": "custom", "favicon": False, "touch_icon": False})
        self.assertEqual(self.req("/logo.svg")[2], b"<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.assertEqual(self.req("/favicon.svg")[0], 404)  # no CANARY icon for a build with its own logo
        self.assertEqual(self.req("/apple-touch-icon.png")[0], 404)

    def test_preview_request_numbers_start_from_the_clock(self):
        # The server drops a plane request whose number is below the newest it has seen for the connection id, and the id outlives a
        # page load (sessionStorage), so a page that restarted its numbers at 0 after a visit to another page was shown black.
        js = (Path(server.STATIC_DIR) / "preview.js").read_text()
        self.assertIn("seq = Date.now()", js)
        self.assertNotIn("seq = 0", js)

    def test_the_source_tree_holds_no_canary_artwork_or_trademark_wording(self):
        static = Path(server.STATIC_DIR)
        self.assertEqual(sorted(p.name for p in static.iterdir()),
                         ["app.js", "collimate.css", "collimate.html", "collimate.js", "common.js", "config.html", "config.js", "data.html", "data.js", "index.html",
                          "offset.html", "offset.js", "preview-live.js", "preview.css", "preview.html", "preview.js", "style.css"])
        for path in ("/", "/preview", "/data", "/collimate"):
            page = self.req(path)[2].decode()
            self.assertIn('id="brand"', page)
            if path == "/preview":
                # the one inline graphic is the measure button's ruler icon, a plain tool icon and not artwork of the instrument or its brand
                self.assertEqual(page.count("<svg"), 1)
                button = page[page.index('id="measure"'):]
                self.assertLess(button.index("<svg"), button.index("</button>"))
            else:
                self.assertNotIn("<svg", page)
            self.assertNotIn("trademark", page.lower())
            self.assertNotIn('id="ident"', page)

    def test_the_collimation_page_is_served_and_its_api_checks_the_header_and_the_position(self):
        for path, ctype in (("/collimate", "text/html"), ("/collimate.js", "text/javascript"), ("/collimate.css", "text/css")):
            code, headers, body = self.req(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(ctype), path)
        for page in ("/", "/preview", "/data", "/collimate"):
            self.assertNotIn('href="/collimate"', self.req(page)[2].decode(), page)           # not one of the tabs
        config = self.req("/config")[2].decode()
        self.assertEqual(config.count('href="/collimate"'), 1)                               # its own panel at the foot of the Config page
        self.assertGreater(config.index('href="/collimate"'), config.index('id="wificard"'))
        for name in ("openfile", "viewbanner", "viewclose"):
            self.assertIn('id="%s"' % name, self.req("/collimate")[2].decode())
        code, _, body = self.req("/api/collimate/info")
        info = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(info["default_spacing"], 6)
        self.assertEqual([s["spacing"] for s in info["spacings"]], [3, 4, 5, 6, 7])
        self.assertEqual(json.loads(self.req("/api/collimate/status")[2])["measurements"], [])
        self.assertEqual(self.req("/api/collimate/measure", "POST", headers={}, data=b"{}")[0], 403)          # no X-CANARY header
        self.assertEqual(self.post_json("/api/collimate/measure", {"spacing": 6, "label": "9Z"})[0], 400)
        self.assertEqual(self.post_json("/api/collimate/save", {})[0], 400)                                    # nothing to save
        self.assertEqual(self.req("/api/collimate/preview.png")[0], 404)                                       # no preview frame yet
        self.assertEqual(self.post_json("/api/collimate/measure", {"spacing": 6, "label": "0A"})[0], 400)       # no preview running
        self.assertFalse(json.loads(self.req("/api/collimate/status")[2])["preview"]["active"])
        self.assertEqual(self.req("/api/collimate/reports/..%2Fsettings.json")[0], 404)

    def test_the_offset_page_is_served_below_the_collimation_card_and_its_api_checks_the_header(self):
        for path, ctype in (("/offset", "text/html"), ("/offset.js", "text/javascript")):
            code, headers, body = self.req(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(ctype), path)
        config = self.req("/config")[2].decode()
        self.assertEqual(config.count('href="/offset"'), 1)
        self.assertGreater(config.index('href="/offset"'), config.index('href="/collimate"'))
        for page in ("/", "/preview", "/data", "/collimate"):
            self.assertNotIn('href="/offset"', self.req(page)[2].decode(), page)                # not one of the tabs
        info = json.loads(self.req("/api/offset/info")[2])
        self.assertEqual((info["gap_mm"], info["gap_ok"], info["current"]), (50.0, True, None))
        st = json.loads(self.req("/api/offset/status")[2])
        self.assertEqual((st["positions"], st["result"], st["preview"]["active"]), ({}, None, False))
        self.assertEqual(self.req("/api/offset/measure", "POST", headers={}, data=b"{}")[0], 403)
        self.assertEqual(self.post_json("/api/offset/measure", {"position": "moon"})[0], 400)
        self.assertEqual(self.post_json("/api/offset/measure", {"position": "camera"})[0], 400)       # no preview running
        self.assertEqual(self.post_json("/api/offset/apply", {})[0], 400)                             # nothing to keep
        self.assertEqual(self.req("/api/offset/preview.png")[0], 404)
        self.assertEqual(self.req("/api/offset/reports/nothing.json")[0], 404)
        self.assertEqual(self.req("/api/offset/reports/..%2Fsettings.json")[0], 404)
        self.assertEqual(self.post_json("/api/offset/clear", {})[0], 200)

    def test_each_page_links_to_the_others_and_the_image_and_data_sections_live_on_their_own_pages(self):
        status, preview_page, data = (self.req(p)[2].decode() for p in ("/", "/preview", "/data"))
        for page in (status, preview_page, data):
            for href in ('href="/"', 'href="/preview"', 'href="/data"'):
                self.assertIn(href, page)
        self.assertNotIn('id="capture"', status)       # no capture button on the status page (it has been off the preview page too since its source entry was removed)
        self.assertNotIn('id="runs"', status)          # the runs list is on the data page
        self.assertIn('id="livebox"', preview_page)    # the live camera controls are on the preview page
        self.assertIn('id="runs"', data)

    def post_json(self, path, obj, headers=None):
        hdrs = {"X-CANARY": "1", "Content-Type": "application/json"} if headers is None else headers
        return self.req(path, "POST", headers=hdrs, data=json.dumps(obj).encode())

    def wait_for(self, cond, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end and not cond():
            time.sleep(0.01)
        return cond()

    def test_the_laser_and_camera_settings_are_saved_checked_and_kept_with_the_other_settings(self):
        code, _, out = self.req("/api/optics")
        body = json.loads(out)
        self.assertEqual((code, body["optics"]), (200, {"laser_duty": 60.0, "laser_pulse_us": 0.2, "gain": 0}))   # none saved: the defaults
        self.assertEqual(body["limits"]["laser_duty"], [0.0, 60.0])
        self.assertEqual(body["limits"]["laser_pulse_us"], [0.04, 1.0])
        self.assertEqual(self.post_json("/api/optics", {"laser_duty": 30, "laser_pulse_us": 0.5, "gain": 2}, headers={})[0], 403)
        for bad in ({}, {"laser_duty": 61, "laser_pulse_us": 0.2, "gain": 0}, {"laser_duty": 10, "laser_pulse_us": 0.01, "gain": 0}, {"laser_duty": 10, "laser_pulse_us": 1.5, "gain": 0},
                    {"laser_duty": 10, "laser_pulse_us": 0.2, "gain": 101}, {"laser_duty": "5", "laser_pulse_us": 0.2, "gain": 0},
                    {"laser_duty": True, "laser_pulse_us": 0.2, "gain": 0}):
            self.assertEqual(self.post_json("/api/optics", bad)[0], 400, bad)
        self.assertEqual(self.req("/api/optics", "POST", headers={"X-CANARY": "1"}, data=b"[1]")[0], 400)
        self.post_json("/api/autostart", {"enabled": True})
        self.post_json("/api/sampling", {"rate_hz": 0.5})
        code, _, out = self.post_json("/api/optics", {"laser_duty": 30, "laser_pulse_us": 0.5, "gain": 2})
        self.assertEqual((code, json.loads(out)["optics"]), (200, {"laser_duty": 30.0, "laser_pulse_us": 0.48, "gain": 2}))   # 40 ns steps
        self.assertEqual(json.loads(self.req("/api/optics")[2])["optics"]["laser_duty"], 30.0)
        self.assertEqual(json.loads(self.post_json("/api/optics", {"laser_duty": 30, "laser_pulse_us": 1.0, "gain": 2})[2])["optics"]["laser_pulse_us"], 1.0)   # the limit itself is allowed
        saved = json.loads((self.data / "settings.json").read_text())
        self.assertEqual(saved["autostart"], {"enabled": True})        # the sampling-at-boot and sampling-rate settings are not lost
        self.assertEqual(saved["sampling"], {"rate_hz": 0.5})
        self.assertEqual(saved["optics"]["gain"], 2)

    def test_the_temperature_limit_settings_are_saved_checked_and_kept_with_the_other_settings(self):
        code, _, out = self.req("/api/thermal")
        body = json.loads(out)
        self.assertEqual(code, 200)
        self.assertEqual(body["settings"], {"STOP_C": 44.0, "RESUME_C": 41.0, "APPLY_BELOW_MV": 4150.0, "RELEASE_ABOVE_MV": 4170.0})   # none saved: the defaults
        self.assertEqual(body["limits"]["STOP_C"], [35.0, 60.0])
        good = {"STOP_C": 43, "RESUME_C": 40, "APPLY_BELOW_MV": 4100, "RELEASE_ABOVE_MV": 4200}
        self.assertEqual(self.post_json("/api/thermal", good, headers={})[0], 403)
        for bad in ({}, dict(good, STOP_C=36, RESUME_C=40), dict(good, STOP_C=70), dict(good, RELEASE_ABOVE_MV=4000), dict(good, STOP_C="43")):
            self.assertEqual(self.post_json("/api/thermal", bad)[0], 400, bad)
        self.assertEqual(self.req("/api/thermal", "POST", headers={"X-CANARY": "1"}, data=b"[1]")[0], 400)
        self.post_json("/api/sampling", {"rate_hz": 0.5})
        code, _, out = self.post_json("/api/thermal", good)
        self.assertEqual((code, json.loads(out)["settings"]["STOP_C"]), (200, 43.0))
        self.assertEqual(json.loads(self.req("/api/thermal")[2])["settings"]["RELEASE_ABOVE_MV"], 4200.0)
        saved = json.loads((self.data / "settings.json").read_text())
        self.assertEqual(saved["sampling"], {"rate_hz": 0.5})
        self.assertEqual(saved["thermal"]["RESUME_C"], 40.0)

    def test_shutdown_needs_the_header_and_the_typed_word(self):
        self.assertEqual(self.post_json("/api/shutdown", {"confirm": "shutdown"}, headers={})[0], 403)
        for body in ({}, {"confirm": ""}, {"confirm": "yes"}, {"confirm": "shut down"}):
            code, _, out = self.post_json("/api/shutdown", body)
            self.assertEqual(code, 400, body)
            self.assertIn("shutdown", json.loads(out)["error"])
        self.assertEqual(self.req("/api/shutdown", "POST", data=b"not json")[0], 400)
        time.sleep(0.2)
        self.assertEqual(self.events, [])                       # nothing was stopped or powered off

    def test_a_shutdown_stops_the_camera_then_powers_off_after_answering(self):
        code, _, out = self.post_json("/api/shutdown", {"confirm": "  Shutdown "})      # case and spaces do not matter
        self.assertEqual((code, json.loads(out)["ok"]), (200, True))
        self.assertTrue(self.wait_for(lambda: self.events == ["live stopped", "poweroff"]))
        self.assertTrue(any("shutdown requested" in m for m in self.logs))
        self.assertTrue(json.loads(self.req("/api/status")[2])["shutting_down"])
        code, _, out = self.post_json("/api/shutdown", {"confirm": "shutdown"})          # asking again while it goes
        self.assertEqual(code, 409)
        self.assertEqual(self.events.count("poweroff"), 1)

    def test_a_board_that_may_not_be_powered_off_from_the_page_is_refused_and_says_so(self):
        self.can_off = False
        self.assertFalse(json.loads(self.req("/api/status")[2])["can_shutdown"])
        code, _, out = self.post_json("/api/shutdown", {"confirm": "shutdown"})
        self.assertEqual(code, 503)
        self.assertIn("install.sh", json.loads(out)["error"])
        time.sleep(0.2)
        self.assertEqual(self.events, [])
        self.can_off = True                                      # the permission is looked at again for the request itself
        self.assertEqual(self.post_json("/api/shutdown", {"confirm": "shutdown"})[0], 200)

    def test_a_failed_power_off_is_logged_and_can_be_tried_again(self):
        def failing():
            self.events.append("poweroff")
            raise RuntimeError("access denied")
        self.app._poweroff = failing
        self.assertEqual(self.post_json("/api/shutdown", {"confirm": "shutdown"})[0], 200)
        self.assertTrue(self.wait_for(lambda: any("power-off failed: access denied" in m for m in self.logs)))
        self.assertFalse(json.loads(self.req("/api/status")[2])["shutting_down"])
        self.assertEqual(self.post_json("/api/shutdown", {"confirm": "shutdown"})[0], 200)

    def test_a_wifi_change_writes_a_private_request_and_starts_the_helper(self):
        self.assertTrue(json.loads(self.req("/api/status")[2])["wifi_change"])
        code, _, out = self.post_json("/api/wifi", {"ssid": "NewNet", "passphrase": "a new passphrase", "repeat": "a new passphrase"})
        self.assertEqual((code, json.loads(out)["ok"]), (200, True), out)
        request = self.data / "wifi-request.json"
        self.assertEqual(json.loads(request.read_text()), {"ssid": "NewNet", "passphrase": "a new passphrase"})
        self.assertEqual(request.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.systemctl_calls[-1], ("start", "--no-block", "canary-wifi-apply.service"))
        self.assertTrue(any("WiFi name and passphrase change requested" in m for m in self.logs))
        self.assertFalse(any("a new passphrase" in m for m in self.logs))
        code, _, out = self.post_json("/api/wifi", {"ssid": "JustName"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(request.read_text()), {"ssid": "JustName"})

    def test_wifi_values_are_checked_before_anything_is_written(self):
        bad = [{}, {"ssid": ""}, {"ssid": "x" * 33}, {"ssid": "t\tab"}, {"ssid": "caf\u00e9"},
               {"passphrase": "short1", "repeat": "short1"}, {"passphrase": "p" * 64, "repeat": "p" * 64},
               {"passphrase": "longenough", "repeat": "different1"}, {"passphrase": "longenough"}]
        for body in bad:
            code, _, out = self.post_json("/api/wifi", body)
            self.assertEqual(code, 400, body)
            self.assertFalse(json.loads(out)["ok"])
        self.assertEqual(self.req("/api/wifi", "POST", data=b"not json")[0], 400)
        self.assertFalse((self.data / "wifi-request.json").exists())
        self.assertFalse(any("wifi-apply" in " ".join(c) for c in self.systemctl_calls if c[0] == "start"))

    def test_a_wifi_change_needs_the_header(self):
        self.assertEqual(self.post_json("/api/wifi", {"ssid": "NewNet"}, headers={})[0], 403)
        self.assertFalse((self.data / "wifi-request.json").exists())

    def test_wifi_cannot_be_changed_where_the_helper_is_not_installed_and_says_so(self):
        self.installed = False
        self.app._wifi_ok = None
        self.assertFalse(json.loads(self.req("/api/status")[2])["wifi_change"])
        code, _, out = self.post_json("/api/wifi", {"ssid": "NewNet"})
        self.assertEqual(code, 503)
        self.assertIn("install.sh", json.loads(out)["error"])
        self.assertFalse((self.data / "wifi-request.json").exists())

    def test_a_helper_that_cannot_be_started_leaves_no_request_behind(self):
        self.systemctl_fail = "Access denied"
        code, _, out = self.post_json("/api/wifi", {"ssid": "NewNet"})
        self.assertEqual(code, 503)
        self.assertIn("Access denied", json.loads(out)["error"])
        self.assertFalse((self.data / "wifi-request.json").exists())

    def test_sampling_at_boot_is_off_by_default_and_the_setting_is_saved(self):
        st = json.loads(self.req("/api/status")[2])["autostart"]
        self.assertEqual((st["enabled"], st["rate_hz"], st["state"]), (False, 1.0, "off"))
        self.assertEqual(self.post_json("/api/autostart", {"enabled": True}, headers={})[0], 403)
        for body in ({}, {"enabled": "yes"}, {"rate_hz": 1}):
            code, _, out = self.post_json("/api/autostart", body)
            self.assertEqual(code, 400, body)
        code, _, out = self.post_json("/api/autostart", {"enabled": True})
        self.assertEqual((code, json.loads(out)["autostart"]["enabled"]), (200, True))
        self.assertEqual(json.loads((self.data / "settings.json").read_text())["autostart"], {"enabled": True})
        st = json.loads(self.req("/api/status")[2])["autostart"]
        self.assertEqual((st["enabled"], st["rate_hz"]), (True, 1.0))
        self.assertTrue(any("sampling at boot on set by" in m for m in self.logs))

    def test_the_sampling_rate_is_one_setting_used_for_boot_start_and_the_space_estimate(self):
        status = lambda: json.loads(self.req("/api/status")[2])
        self.assertEqual(status()["sampling"]["rate_hz"], 1.0)
        self.assertEqual(self.post_json("/api/sampling", {"rate_hz": 0.5}, headers={})[0], 403)
        for body in ({}, {"rate_hz": 3}, {"rate_hz": "fast"}, {"rate_hz": None}):
            self.assertEqual(self.post_json("/api/sampling", body)[0], 400, body)
        code, _, out = self.post_json("/api/sampling", {"rate_hz": 0.5})
        self.assertEqual((code, json.loads(out)["rate_hz"]), (200, 0.5))
        st = status()
        self.assertEqual((st["sampling"]["rate_hz"], st["autostart"]["rate_hz"]), (0.5, 0.5))       # sampling at boot uses it
        if st.get("capacity"):
            self.assertEqual(st["capacity"]["rate_hz"], 0.5)                                         # and so does the run time
            self.assertEqual(st["capacity"]["seconds"], st["capacity"]["frames"] / 0.5)
        self.assertEqual(self.post_json("/api/acquisition/start", {})[0], 200)                       # no rate: the saved one
        self.assertEqual(self.systemctl_calls[-1], ("start", "canary-acquisition@0.5.service"))
        self.assertEqual(self.post_json("/api/acquisition/start", {"rate_hz": 5})[0], 200)           # an explicit one still works
        self.assertEqual(self.systemctl_calls[-1], ("start", "canary-acquisition@5.service"))

    def test_a_rate_saved_for_sampling_at_boot_before_the_separate_setting_is_kept(self):
        (self.data / "settings.json").write_text(json.dumps({"autostart": {"enabled": True, "rate_hz": 0.1}}))
        self.assertEqual(json.loads(self.req("/api/status")[2])["sampling"]["rate_hz"], 0.1)

    def test_the_auxiliary_data_is_saved_checked_and_shown_in_the_status(self):
        self.assertEqual(json.loads(self.req("/api/status")[2])["sampling"]["aux"], {"station_id": "", "note": "", "refractive_index": 1.33, "path_length_mm": 50.0, "offset_mm": None})
        self.assertEqual(self.post_json("/api/aux", {"station_id": "A1"}, headers={})[0], 403)
        for bad in ({"station_id": "x" * 33}, {"note": "y" * 81}, {"station_id": "a;b"}, {"note": "caf\u00e9"}, {"station_id": 5}, {"note": "two\nlines"},
                    {"refractive_index": 0.9}, {"refractive_index": 2.5}, {"refractive_index": "water"}, {"path_length_mm": 0}, {"path_length_mm": 250}, {"path_length_mm": "long"}):
            self.assertEqual(self.post_json("/api/aux", bad)[0], 400, bad)
        self.assertEqual(self.req("/api/aux", "POST", headers={"X-CANARY": "1"}, data=b"[1]")[0], 400)
        self.post_json("/api/optics", {"laser_duty": 30, "laser_pulse_us": 0.5, "gain": 2})
        code, _, out = self.post_json("/api/aux", {"station_id": "  ST-07 ", "note": "dip 3", "refractive_index": 1.0, "path_length_mm": 25})
        expected = {"station_id": "ST-07", "note": "dip 3", "refractive_index": 1.0, "path_length_mm": 25.0}
        self.assertEqual((code, json.loads(out)["aux"]), (200, expected))
        loaded = dict(expected, offset_mm=None)                                                       # what is read back also has the offset (none measured)
        self.assertEqual(json.loads(self.req("/api/status")[2])["sampling"]["aux"], loaded)
        self.assertEqual(json.loads(self.req("/api/preview/info")[2])["aux"], loaded)             # the Preview page's live source uses it
        saved = json.loads((self.data / "settings.json").read_text())
        self.assertEqual(saved["optics"]["gain"], 2)                                                  # the other settings are not lost

    def test_sampling_starts_by_itself_after_the_delay_when_it_is_on_after_a_boot(self):
        self.app.set_sampling_rate(5)
        self.app.set_autostart(True)
        t0 = time.time()
        thread = self.app.begin_autostart()
        self.assertEqual(self.app.autostart_status()["state"], "waiting")
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [])              # not before the delay
        self.assertEqual(json.loads((self.data / "autostart-state.json").read_text()), {"state": "waiting"})
        thread.join(5)
        self.assertGreaterEqual(time.time() - t0, 0.2)
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [("start", "canary-acquisition@5.service")])
        self.assertEqual(self.app.autostart_status()["state"], "started")
        self.assertTrue(any("boot (Config page setting)" in m for m in self.logs))
        self.assertEqual(json.loads((self.data / "autostart-state.json").read_text()), {"state": "started"})     # for the LEDs

    def test_a_restart_of_the_service_does_not_start_sampling_again(self):
        self.app.set_autostart(True)
        self.app.begin_autostart().join(5)                                                       # the boot
        self.active_rate = None
        self.systemctl_calls.clear()
        self.assertIsNone(self.app.begin_autostart())                                            # the marker is there: a restart
        time.sleep(0.4)
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [])

    def test_nothing_starts_when_it_is_off_or_turned_off_before_the_delay_ends(self):
        self.assertIsNone(self.app.begin_autostart())                                            # off
        self.assertTrue((self.data / "autostart-done").exists())                                 # the boot was handled
        (self.data / "autostart-done").unlink()
        self.app.set_autostart(True)
        thread = self.app.begin_autostart()
        self.app.set_autostart(False)                                                         # turned off while waiting
        thread.join(5)
        self.assertEqual(self.app.autostart_status()["state"], "off")
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [])

    def test_sampling_at_boot_reports_why_it_did_not_start(self):
        self.app.set_autostart(True)
        self.installed = False
        self.app.begin_autostart().join(5)
        st = self.app.autostart_status()
        self.assertEqual(st["state"], "failed")
        self.assertIn("not installed", st["error"])
        (self.data / "autostart-done").unlink()
        self.installed = True
        self.app._battery_mv = lambda: 3400.0
        self.app.begin_autostart().join(5)
        st = self.app.autostart_status()
        self.assertEqual(st["state"], "failed")
        self.assertIn("battery low", st["error"])
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [])

    def test_the_config_page_has_the_sampling_at_boot_card(self):
        page = self.req("/config")[2].decode()
        for ident in ('id="bootcard"', 'id="bootenable"', 'id="bootsave"'):
            self.assertIn(ident, page)

    def test_sampling_can_be_started_at_each_rate_and_stopped(self):
        st = json.loads(self.req("/api/status")[2])
        self.assertEqual(st["acquisition_service"], {"installed": True, "rate_hz": None})
        for rate in (5, 1, 0.5, 0.1):
            code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": rate})
            self.assertEqual((code, json.loads(out)["ok"]), (200, True), rate)
            self.assertEqual(self.systemctl_calls[-1], ("start", "canary-acquisition@{:g}.service".format(rate)))
            self.assertEqual(json.loads(self.req("/api/status")[2])["acquisition_service"]["rate_hz"], rate)
            code, _, out = self.post_json("/api/acquisition/stop", {})
            self.assertEqual(code, 200)
            self.assertIn("stopped", json.loads(out)["message"])
            self.assertEqual(self.systemctl_calls[-1][0], "stop")
            self.assertIsNone(json.loads(self.req("/api/status")[2])["acquisition_service"]["rate_hz"])
        self.assertTrue(any("sampling started at 0.5 Hz" in m for m in self.logs))

    def test_only_the_selectable_rates_and_a_deliberate_request_are_accepted(self):
        self.assertEqual(self.post_json("/api/acquisition/start", {"rate_hz": 5}, headers={})[0], 403)
        for body in ({"rate_hz": 2}, {"rate_hz": 0}, {"rate_hz": "fast"}, {"rate_hz": 10}):
            self.assertEqual(self.post_json("/api/acquisition/start", body)[0], 400, body)
        self.assertEqual(self.req("/api/acquisition/start", "POST", data=b"{bad")[0], 400)
        self.assertEqual([c for c in self.systemctl_calls if c[0] == "start"], [])

    def test_sampling_does_not_start_while_the_camera_is_in_use_or_the_service_is_missing_or_systemctl_fails(self):
        with camera_lock.CameraLock("web capture", self.lock):
            code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": 5})
        self.assertEqual(code, 409)
        self.assertIn("web capture", json.loads(out)["error"])
        self.installed = False
        self.app._service = None
        code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": 5})
        self.assertEqual(code, 503)
        self.assertIn("install.sh", json.loads(out)["error"])
        self.installed, self.systemctl_fail = True, "Access denied"
        self.app._service = None
        code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": 5})
        self.assertEqual(code, 503)
        self.assertIn("Access denied", json.loads(out)["error"])
        self.assertEqual(self.post_json("/api/acquisition/stop", {})[0], 200)               # nothing running: nothing to stop

    def test_the_live_camera_must_be_stopped_before_sampling_starts(self):
        self.app.live.state = "running"
        code, _, out = self.post_json("/api/acquisition/start", {"rate_hz": 1})
        self.assertEqual(code, 409)
        self.assertIn("live camera", json.loads(out)["error"])
        self.app.live.state = "stopped"

    def test_the_config_page_has_power_then_rate_then_boot_then_image_information_then_laser_then_clock_then_wifi(self):
        page = self.req("/config")[2].decode()
        order = ['id="powercard"', 'id="ratecard"', 'id="bootcard"', 'id="auxcard"', 'id="opticscard"', 'id="clockcard"', 'id="wificard"']
        positions = [page.index(x) for x in order]
        self.assertEqual(positions, sorted(positions))
        for ident in ('id="raterates"', 'id="ratesave"', 'id="auxstation"', 'id="auxnote2"', 'id="auxsave"', 'id="optlimits"', 'id="shutdown"', 'id="shuttext"',
                      'id="shutgo"', 'id="setclock"'):
            self.assertIn(ident, page)
        for gone in ('id="acqcard"', 'id="acqstart"', 'id="acqrates"', 'id="bootrates"'):
            self.assertNotIn(gone, page)                                    # starting sampling is on the Status page, the rate is set once

    def test_the_status_page_has_the_sampling_panel_and_none_of_the_settings(self):
        page = self.req("/")[2].decode()
        for ident in ('id="acqcard"', 'id="sampling"', 'id="acqstart"', 'id="acqstop"'):
            self.assertIn(ident, page)
        self.assertNotIn("<input", page)
        for ident in ('id="powercard"', 'id="setclock"', 'id="wificard"', 'id="bootcard"', 'id="ratecard"'):
            self.assertNotIn(ident, page)
        self.assertIn('href="/config#clockcard"', page)
        script = (Path(server.STATIC_DIR) / "app.js").read_text()
        self.assertNotIn("Other rates", script)

    def test_confirmations_are_dialogs_in_the_laser_dialogs_style_not_the_browsers_confirm(self):
        static = Path(server.STATIC_DIR)
        for name in ("app.js", "config.js", "data.js", "preview.js", "preview-live.js", "common.js"):
            text = (static / name).read_text().replace("askConfirm(", "")
            self.assertNotIn("confirm(", text, name)               # the browser's own box
        self.assertIn("function askConfirm(", (static / "common.js").read_text())
        for name, ask in (("data.js", '"Delete run"'), ("config.js", '"Change WiFi settings"'), ("config.js", '"Set the clock"')):
            self.assertIn("askConfirm(" + ask, (static / name).read_text())
        css = (static / "style.css").read_text()
        self.assertIn("dialog {", css)                                  # shared by all the pages
        self.assertNotIn("dialog {", (static / "preview.css").read_text())

    def test_the_viewer_core_has_no_instrument_code_and_the_live_part_fills_in_its_extension_points(self):
        # preview.js is shared with the CANARY-explorer repository (SYNC.md there); what only the instrument has is in preview-live.js
        static = Path(server.STATIC_DIR)
        core = (static / "preview.js").read_text()
        live = (static / "preview-live.js").read_text()
        for needle in ("/api/preview/live", "laserdlg", "liveCall", "recgo", "autogo", "bgcollect", "api/capture", "livebox", "drawAutoRegion", "showBlocked"):
            self.assertNotIn(needle, core, needle)
        for hook in ("skipRender", "ignoreError", "lowRes", "blocked", "paint", "saveTag", "updateControls", "sourceIndex", "addSources", "preferSource",
                     "leaveSource", "chooseSource", "afterSource", "checkInfo", "initBlocked", "started"):
            self.assertIn("ext." + hook + " = ", live, hook)                      # every hook the live part sets
            self.assertIn("ext." + hook, core, hook)                              # is one the core calls
        page = self.req("/preview")[2].decode()
        self.assertLess(page.index("viewer:begin"), page.index('id="cv"'))
        self.assertLess(page.index('id="cv"'), page.index("viewer:end"))
        self.assertLess(page.index("preview.js"), page.index("preview-live.js"))      # the core first: the live part fills in its `ext`
        shared = page[page.index("viewer:begin"):page.index("viewer:end")]
        for marked in ('id="livebox"',):
            self.assertIn("data-instrument-only", shared[shared.index(marked) - 40:shared.index(marked) + 60])
        self.assertNotIn('id="capture"', page)

    def test_the_preview_has_a_measure_tool_beside_the_zoom_buttons(self):
        page = self.req("/preview")[2].decode()
        self.assertLess(page.index('id="zfit"'), page.index('id="measure"'))              # in the same group as - + fit
        script = (Path(server.STATIC_DIR) / "preview.js").read_text()
        for needle in ("function setMeasuring(", "function measureClick(", "function drawMeasure(", "measureUm(", "drawMeasure();"):
            self.assertIn(needle, script)                                                  # drawn inside paint(), so a saved view carries the line
        self.assertIn("canvas.measuring", (Path(server.STATIC_DIR) / "preview.css").read_text())

    def test_the_wifi_settings_are_on_the_config_page_and_not_the_status_page(self):
        status_page = self.req("/")[2].decode()
        config_page = self.req("/config")[2].decode()
        for ident in ('id="wificard"', 'id="wifissid"', 'id="wifipass"', 'id="wifirepeat"', 'id="wifigo"'):
            self.assertIn(ident, config_page)
            self.assertNotIn(ident, status_page)
        for page in (status_page, config_page, self.req("/data")[2].decode(), self.req("/preview")[2].decode()):
            self.assertIn('<a href="/config"', page)

    def test_the_status_reports_a_crashed_pmic_interrupt_thread(self):
        from web import status as status_mod
        import test_bootlog
        with tempfile.TemporaryDirectory() as d:
            proc = test_bootlog.fake_proc(d, test_bootlog.PMIC_IRQ, {1: "systemd"})
            self.assertEqual(status_mod.pmic_irq_state(proc), "dead")
        with mock.patch.object(status_mod, "pmic_irq_state", return_value="dead"):
            collector = status_mod.StatusCollector(lock_path=str(self.lock), state_path=str(self.state))
            self.assertEqual(collector.collect()["pmic_irq"], "dead")
        page = (Path(server.STATIC_DIR) / "app.js").read_text()
        self.assertIn('st.pmic_irq === "dead"', page)

    def test_status_is_json(self):
        code, _, body = self.req("/api/status")
        self.assertEqual((code, json.loads(body)["system_id"]), (200, "canary-22e5"))

    def test_capture_then_fetch_the_image_and_its_metadata(self):
        self.assertEqual(self.req("/api/capture/latest.png")[0], 404)
        code, _, body = self.req("/api/capture", "POST")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["ok"])
        code, headers, body = self.req("/api/capture/latest.png")
        self.assertEqual((code, headers["Content-Type"]), (200, "image/png"))
        self.assertEqual(body[:8], png.SIGNATURE)
        self.assertEqual(json.loads(self.req("/api/capture/latest.json")[2])["n"], 1)

    def test_a_busy_camera_gives_409_and_a_failed_capture_503(self):
        self.grabber.error = camera_lock.CameraBusy("the camera is in use by acquisition (pid 5)")
        code, _, body = self.req("/api/capture", "POST")
        self.assertEqual(code, 409)
        self.assertIn("acquisition", json.loads(body)["error"])
        self.grabber.error = capture.CaptureError("no frame arrived")
        self.assertEqual(self.req("/api/capture", "POST")[0], 503)
        self.grabber.error = RuntimeError("boom")
        self.assertEqual(self.req("/api/capture", "POST")[0], 500)

    def test_a_second_capture_while_one_runs_is_refused(self):
        self.grabber.gate = threading.Event()
        results = []
        t = threading.Thread(target=lambda: results.append(self.req("/api/capture", "POST")[0]))
        t.start()
        for _ in range(100):
            if not self.app._capture_lock.acquire(blocking=False):
                break
            self.app._capture_lock.release()
            threading.Event().wait(0.02)
        self.assertEqual(self.req("/api/capture", "POST")[0], 409)
        self.grabber.gate.set()
        t.join(10)
        self.assertEqual(results, [200])

    def test_a_post_without_the_header_is_refused_and_does_not_touch_the_camera(self):
        code, _, body = self.req("/api/capture", "POST", headers={})
        self.assertEqual(code, 403)
        self.assertIn("X-CANARY", json.loads(body)["error"])
        self.assertEqual(self.grabber.count, 0)

    def post_clock(self, value, **kw):
        return self.req("/api/clock", "POST", data=json.dumps({"unix_time": value}).encode(), **kw)

    def test_the_clock_is_set_from_the_browsers_time(self):
        code, _, body = self.post_clock(1_790_000_000.5)
        self.assertEqual(code, 200)
        self.assertEqual(self.clock_calls, [1_790_000_000.5])
        out = json.loads(body)
        self.assertTrue(out["ok"])
        self.assertEqual(out["result"]["system_after_unix"], 1_790_000_000.5)
        self.assertTrue(any("clock set from" in l and "2026-09-21 14:13:20" in l for l in self.logs), self.logs)

    def test_a_clock_post_without_the_header_is_refused_and_changes_nothing(self):
        code, _, _ = self.req("/api/clock", "POST", headers={}, data=b'{"unix_time": 1790000000}')
        self.assertEqual(code, 403)
        self.assertEqual(self.clock_calls, [])

    def test_bad_clock_requests_are_400(self):
        for data in (b"", b"not json", b"[]", b"{}", b'{"unix_time": "now"}', b'{"unix_time": 5}',
                     b'{"unix_time": true}', b'{"unix_time": 99999999999}', b'{"unix_time": null}'):
            code, _, body = self.req("/api/clock", "POST", data=data)
            self.assertEqual(code, 400, data)
            self.assertFalse(json.loads(body)["ok"])
        self.assertEqual(self.clock_calls, [])

    def test_the_clock_cannot_be_set_while_the_camera_is_in_use(self):
        with camera_lock.CameraLock("acquisition (pid 7)", self.lock):
            code, _, body = self.post_clock(1_790_000_000)
        self.assertEqual(code, 409)
        self.assertIn("acquisition", json.loads(body)["error"])
        self.assertEqual(self.clock_calls, [])

    def test_a_clock_that_cannot_be_set_is_503_and_other_failures_500(self):
        self.clock_error = clock.ClockError("no permission to set the system clock (the service needs CAP_SYS_TIME)")
        code, _, body = self.post_clock(1_790_000_000)
        self.assertEqual(code, 503)
        self.assertIn("CAP_SYS_TIME", json.loads(body)["error"])
        self.clock_error = RuntimeError("boom")
        self.assertEqual(self.post_clock(1_790_000_000)[0], 500)

    def test_an_rtc_failure_is_reported_in_the_log_and_the_result(self):
        original = self.app.clock_setter
        self.app.clock_setter = lambda t: dict(original(t), rtc_error="no response", rtc_unix=None)
        code, _, body = self.post_clock(1_790_000_000)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["result"]["rtc_error"], "no response")
        self.assertTrue(any("RTC: no response" in l for l in self.logs))

    RUN = "20261007T180000"

    def make_run(self, n=6, name=None):
        d = self.data / (name or self.RUN)
        d.mkdir()
        for i in range(n):
            (d / "frame_20261007T180000_{:03d}ms_{:06d}.tiff".format(100 + i, i)).write_bytes(bytes([i]) * 3000 + b"tail")
        (d / "events.log").write_text("start\nfinished\n")
        return d

    def zip_of(self, body):
        import io
        import zipfile
        return zipfile.ZipFile(io.BytesIO(body))

    def test_the_client_address_comes_from_the_proxy_header_only_for_local_connections(self):
        self.make_run(n=1)
        self.req("/api/runs/" + self.RUN, "DELETE", headers={"X-CANARY": "1", "X-Forwarded-For": "192.168.4.121"})
        self.assertTrue(any("at the request of 192.168.4.121" in l for l in self.logs), self.logs)
        self.logs.clear()
        self.make_run(n=1)
        self.req("/api/runs/" + self.RUN, "DELETE", headers={"X-CANARY": "1", "X-Forwarded-For": "not an address; rm -rf"})
        self.assertTrue(any("at the request of 127.0.0.1" in l for l in self.logs), self.logs)  # junk is ignored

    def test_a_run_can_be_deleted_and_is_logged(self):
        d = self.make_run(n=4)
        keep = self.make_run(n=1, name="20261007T190000")
        code, _, body = self.req("/api/runs/" + self.RUN, "DELETE")
        self.assertEqual(code, 200)
        out = json.loads(body)
        self.assertTrue(out["ok"])
        self.assertEqual(out["deleted"]["frames"], 4)
        self.assertFalse(d.exists())
        self.assertTrue(keep.exists())
        self.assertTrue(any("deleted run %s (4 frames" % self.RUN in l for l in self.logs), self.logs)
        names = [r["name"] for r in json.loads(self.req("/api/runs")[2])["runs"]]
        self.assertEqual(names, ["20261007T190000"])

    def test_the_runs_between_two_dates_can_be_counted_and_deleted_and_it_is_logged(self):
        early = self.make_run(n=2, name="20261006T100000")
        d1 = self.make_run(n=3, name="20261007T100000")
        d2 = self.make_run(n=1, name="20261008T100000")
        late = self.make_run(n=1, name="20261009T100000")
        post = lambda req: self.req("/api/runs/delete-between", "POST", data=json.dumps(req).encode(), headers={"X-CANARY": "1", "Content-Type": "application/json"})
        dates = json.loads(self.req("/api/runs/dates")[2])
        self.assertEqual(dates, {"ok": True, "dates": [{"date": "2026-10-06", "runs": 1}, {"date": "2026-10-07", "runs": 1}, {"date": "2026-10-08", "runs": 1}, {"date": "2026-10-09", "runs": 1}]})
        code, _, body = post({"from": "2026-10-07", "to": "2026-10-08", "dry_run": True})
        out = json.loads(body)
        self.assertEqual((code, out["ok"], out["runs"], out["frames"]), (200, True, 2, 4))
        self.assertTrue(d1.exists() and d2.exists())                                  # counted only
        with camera_lock.CameraLock("acquisition (pid 9)", self.lock):
            self.assertEqual(post({"from": "2026-10-07", "to": "2026-10-08", "dry_run": True})[0], 200)   # counting is allowed while the camera is in use
            code, _, body = post({"from": "2026-10-07", "to": "2026-10-08"})
        self.assertEqual(code, 409)
        self.assertIn("camera is in use", json.loads(body)["error"])
        self.assertTrue(d1.exists() and d2.exists())
        code, _, body = post({"from": "2026-10-07", "to": "2026-10-08"})
        out = json.loads(body)
        self.assertEqual((code, out["runs"], out["frames"], out["left"]), (200, 2, 4, []))
        self.assertTrue(early.exists() and late.exists() and not d1.exists() and not d2.exists())
        self.assertTrue(any("deleted 2 runs started from 2026-10-07 to 2026-10-08 (4 frames" in l for l in self.logs), self.logs)
        for bad in ({}, {"from": "yesterday", "to": "2026-10-09"}, {"from": "2026-10-09"}, {"from": "2026-10-09", "to": "2026-10-08"}, {"from": 5, "to": 6}):
            self.assertEqual(post(bad)[0], 400, bad)
        self.assertEqual(self.req("/api/runs/delete-between", "POST", data=b"{}", headers={})[0], 403)     # needs the header
        self.assertTrue(early.exists() and late.exists())

    def test_a_delete_without_the_header_is_refused_and_deletes_nothing(self):
        d = self.make_run()
        code, _, body = self.req("/api/runs/" + self.RUN, "DELETE", headers={})
        self.assertEqual(code, 403)
        self.assertTrue(d.exists())

    def test_deleting_is_refused_while_the_camera_is_in_use(self):
        d = self.make_run()
        with camera_lock.CameraLock("acquisition (pid 9)", self.lock):
            code, _, body = self.req("/api/runs/" + self.RUN, "DELETE")
        self.assertEqual(code, 409)
        self.assertIn("camera is in use", json.loads(body)["error"])
        self.assertTrue(d.exists())

    def test_deleting_an_unknown_or_invalid_run_is_404_and_a_folder_with_other_files_is_409(self):
        d = self.make_run()
        for run in ("nothere", "..%2F..", "a%2Fb"):
            self.assertEqual(self.req("/api/runs/" + run, "DELETE")[0], 404, run)
        (d / "notes.txt").write_text("not data")
        code, _, body = self.req("/api/runs/" + self.RUN, "DELETE")
        self.assertEqual(code, 409)
        self.assertIn("not acquisition data", json.loads(body)["error"])
        self.assertEqual(len(list(d.iterdir())), 8)  # nothing was deleted
        self.assertEqual(self.req("/api/status", "DELETE")[0], 404)  # DELETE is only for runs

    def test_the_runs_are_listed_with_their_sizes(self):
        self.make_run(n=6)
        code, _, body = self.req("/api/runs")
        out = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(out["root"], str(self.data))
        self.assertIsNone(out["paused"])
        run = out["runs"][0]
        self.assertEqual((run["name"], run["frames"], run["active"]), (self.RUN, 6, False))
        self.assertEqual(run["bytes"], 6 * 3004 + len("start\nfinished\n"))

    def test_without_a_fixed_data_root_the_app_follows_the_data_store_when_it_appears(self):
        import datastore
        store = Path(self._btmp.name) / "srv-data"
        home = Path(self._btmp.name) / "fallback-home"
        saved = datastore.DATA_ROOT
        datastore.DATA_ROOT = str(store)
        try:
            app = WebApp(FakeCollector(), self.grabber, Branding(self.override, [self.default]),
                         lock_path=str(self.lock), state_path=str(self.state))
            before = app.data_root
            self.assertNotEqual(before, store)       # the store does not exist yet: the fallback is used
            store.mkdir()
            self.assertEqual(app.data_root, store)   # picked up without a restart
            run = store / "20261007T180000"
            run.mkdir()
            (run / "frame_20261007T180000_100ms_000000.tiff").write_bytes(b"x" * 10)
            out = app.runs()
            self.assertEqual((out["root"], [r["name"] for r in out["runs"]]), (str(store), ["20261007T180000"]))
        finally:
            datastore.DATA_ROOT = saved

    def test_a_run_being_written_is_marked_active_and_downloads_are_paused(self):
        self.make_run()
        self.state.write_text(json.dumps({"running": True, "output_dir": "/srv/canary/data/" + self.RUN}))
        with camera_lock.CameraLock("acquisition (pid 9)", self.lock):
            out = json.loads(self.req("/api/runs")[2])
        self.assertTrue(out["runs"][0]["active"])
        self.assertIn("acquisition", out["paused"])

    def test_a_run_downloads_as_a_zip_compressed_while_sending(self):
        self.make_run(n=6)
        code, headers, body = self.req("/download/%s.zip" % self.RUN)
        self.assertEqual(code, 200)
        self.assertEqual(headers["Content-Type"], "application/zip")
        self.assertIn('filename="%s.zip"' % self.RUN, headers["Content-Disposition"])
        self.assertEqual(headers["X-Accel-Buffering"], "no")
        self.assertIsNone(headers["Content-Length"])  # streamed: the length is not known up front
        with self.zip_of(body) as zf:
            self.assertIsNone(zf.testzip())
            names = zf.namelist()
            self.assertEqual(names[0], "%s/events.log" % self.RUN)
            self.assertEqual(len(names), 7)
            self.assertEqual(zf.read(names[1]), bytes([0]) * 3000 + b"tail")
            self.assertEqual(zf.getinfo(names[1]).compress_type, 8)  # Deflate
            self.assertLess(zf.getinfo(names[1]).compress_size, 3004 // 5)
        self.assertTrue(any("download of %s (7 files" % self.RUN in l for l in self.logs), self.logs)

    def test_a_download_can_be_limited_to_a_range_of_frames(self):
        self.make_run(n=6)
        code, headers, body = self.req("/download/%s.zip?from=2&to=3" % self.RUN)
        self.assertEqual(code, 200)
        self.assertIn("_frames-2-3.zip", headers["Content-Disposition"])
        with self.zip_of(body) as zf:
            self.assertEqual(len(zf.namelist()), 3)  # events.log and two frames

    def test_bad_or_unknown_downloads_are_refused(self):
        self.make_run()
        self.assertEqual(self.req("/download/%s.zip?from=abc" % self.RUN)[0], 400)
        for path in ("/download/nothere.zip", "/download/..%2F..%2Fetc.zip", "/download/a%2Fb.zip", "/download/.zip",
                     "/files/%s/notes.txt" % self.RUN, "/files/%s/../../etc/passwd" % self.RUN,
                     "/files/..%%2f%s/events.log" % self.RUN, "/files/%s" % self.RUN, "/files/"):
            self.assertEqual(self.req(path)[0], 404, path)

    def test_downloads_are_paused_while_the_camera_is_in_use(self):
        self.make_run()
        with camera_lock.CameraLock("acquisition (pid 9)", self.lock):
            for path in ("/download/%s.zip" % self.RUN, "/files/%s/events.log" % self.RUN):
                code, _, body = self.req(path)
                self.assertEqual(code, 409, path)
                self.assertIn("paused", json.loads(body)["error"])

    def test_a_single_file_is_sent_whole_or_in_a_range(self):
        d = self.make_run(n=2)
        name = sorted(p.name for p in d.glob("frame_*"))[1]
        data = (d / name).read_bytes()
        code, headers, body = self.req("/files/%s/%s" % (self.RUN, name))
        self.assertEqual((code, body, headers["Accept-Ranges"], headers["Content-Type"]), (200, data, "bytes", "image/tiff"))
        code, headers, body = self.req("/files/%s/%s" % (self.RUN, name), headers={"Range": "bytes=10-19"})
        self.assertEqual((code, body), (206, data[10:20]))
        self.assertEqual(headers["Content-Range"], "bytes 10-19/%d" % len(data))
        code, headers, body = self.req("/files/%s/%s" % (self.RUN, name), headers={"Range": "bytes=%d-" % (len(data) - 4)})
        self.assertEqual((code, body), (206, b"tail"))
        code, headers, _ = self.req("/files/%s/%s" % (self.RUN, name), headers={"Range": "bytes=99999-"})
        self.assertEqual(code, 416)
        self.assertEqual(headers["Content-Range"], "bytes */%d" % len(data))
        code, headers, body = self.req("/files/%s/events.log" % self.RUN)
        self.assertEqual((code, body, headers["Content-Type"]), (200, b"start\nfinished\n", "text/plain; charset=utf-8"))

    def test_a_symlink_is_not_served_even_with_a_frame_name(self):
        d = self.make_run(n=1)
        outside = Path(self._btmp.name) / "outside.txt"
        outside.write_text("secret")
        link = "frame_20261007T180000_999ms_000099.tiff"
        (d / link).symlink_to(outside)
        self.assertEqual(self.req("/files/%s/%s" % (self.RUN, link))[0], 404)
        with self.zip_of(self.req("/download/%s.zip" % self.RUN)[2]) as zf:
            self.assertNotIn("%s/%s" % (self.RUN, link), zf.namelist())

    def test_routine_polling_is_not_logged_but_errors_are(self):
        import contextlib
        import io
        loud = server.make_server(self.app, "127.0.0.1", 0)
        port = loud.server_address[1]
        t = threading.Thread(target=lambda: loud.serve_forever(poll_interval=0.02), daemon=True)
        t.start()
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                for path in ("/api/status", "/", "/api/runs"):
                    urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=5).read()
                before = err.getvalue()
                try:
                    urllib.request.urlopen("http://127.0.0.1:%d/nothing" % port, timeout=5)
                except urllib.error.HTTPError:
                    pass
        finally:
            loud.shutdown()
            loud.server_close()
        self.assertEqual(before, "")                 # successful GETs left no log lines
        self.assertIn("404", err.getvalue())         # a failure did

    def test_unknown_paths_and_traversal_are_404(self):
        for path in ("/nothing", "/../server.py", "/static/index.html", "/api/capture"):
            self.assertEqual(self.req(path)[0], 404, path)
        self.assertEqual(self.req("/api/status", "POST")[0], 404)

    def test_capture_in_progress_is_a_camera_busy(self):
        self.assertTrue(issubclass(CaptureInProgress, camera_lock.CameraBusy))


if __name__ == "__main__":
    unittest.main()


class RtcTempReaderTests(unittest.TestCase):
    def reader(self, regs=None, fail=False):
        outer = self
        outer.opened = 0
        outer.now = 100.0

        class Bus:
            def __init__(self, path):
                outer.opened += 1
                if fail:
                    raise OSError("no bus")

            def transfer(self, addr, write=b"", read=0):
                outer.sent = (addr, write, read)
                return bytes(regs)

            def close(self):
                pass

        return status.RtcTempReader(bus_factory=Bus, clock=lambda: outer.now)

    def test_decodes_whole_degrees_and_quarters(self):
        self.assertEqual(self.reader([25, 0x40]).read(), (25.25, None))
        self.assertEqual(self.sent, (0x68, b"\x11", 2))

    def test_decodes_below_zero(self):
        self.assertEqual(self.reader([0xFF, 0xC0]).read(), (-0.25, None))  # -1 + 0.75

    def test_is_cached_for_a_few_seconds(self):
        r = self.reader([20, 0])
        r.read()
        self.now += 5.0
        r.read()
        self.assertEqual(self.opened, 1)
        self.now += 6.0
        r.read()
        self.assertEqual(self.opened, 2)

    def test_a_bus_error_is_reported_not_raised(self):
        self.assertEqual(self.reader(fail=True).read(), (None, "no bus"))
