# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the acquisition loop's stall, recovery and shutdown logic (issue #32),
using simulated hardware and a fake clock. Run from src/canary:
    python3 -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import acquisition  # noqa: E402
import storage  # noqa: E402
from hardware import RAW_FRAME_BYTES  # noqa: E402

FRAME = bytes(RAW_FRAME_BYTES)

# the tests must not depend on how full the machine running them is
acquisition._disk_free = lambda path: 10 ** 13


class FakeClock:
    def __init__(self):
        self.t = 1_700_000_000.0

    def __call__(self):
        return self.t


class FakeHardware:
    """Streams scripted sessions. Each session is a dict: frames (how many frames it
    delivers before going silent) and optionally camera_back (result of the power
    cycle that precedes it)."""

    def __init__(self, clock, sessions, camera_appears=True, interval=0.2, fail_setup=False):
        self.clock = clock
        self.sessions = sessions
        self.camera_appears = camera_appears
        self.interval = interval
        self.fail_setup = fail_setup
        self.calls = []
        self.session = -1
        self.left = 0
        self.stream_up = False
        self.cycle_results = []

    def boost_on(self): self.calls.append("boost_on")
    def boost_off(self): self.calls.append("boost_off")

    def wait_camera(self, timeout):
        self.calls.append("wait_camera")
        return self.camera_appears

    def camera_setup(self):
        self.calls.append("camera_setup")
        if self.fail_setup:
            raise RuntimeError("camera busy")

    def triggers_start(self): self.calls.append("triggers_start")
    def laser_set(self, percent): self.calls.append(("laser_set", percent))
    def triggers_stop(self): self.calls.append("triggers_stop")

    def start_stream(self):
        self.calls.append("start_stream")
        self.session += 1
        s = self.sessions[self.session] if self.session < len(self.sessions) else {"frames": 0}
        self.left = s["frames"]
        self.stream_up = True

    def stop_stream(self):
        self.calls.append("stop_stream")
        self.stream_up = False

    def power_cycle_camera(self):
        self.calls.append("power_cycle")
        idx = self.session + 1
        s = self.sessions[idx] if idx < len(self.sessions) else {}
        return s.get("camera_back", True)

    def read_frame(self, timeout):
        if self.stream_up and self.left > 0:
            self.left -= 1
            self.clock.t += self.interval
            return FRAME
        self.clock.t += timeout
        return None


def run_acq(sessions, tmp, count=None, stop_after=None, **hwkw):
    clock = FakeClock()
    hw = FakeHardware(clock, sessions, **hwkw)
    lines = []
    acq_kwargs = {}
    holder = {}

    def should_stop():
        return stop_after is not None and holder["a"].written >= stop_after

    acq = acquisition.Acquisition(
        hw, tmp, count=count, clock=clock, out=lines.append, progress_interval=2.0,
        write_frame=lambda path, y, desc: path.write_bytes(desc.encode()),
        should_stop=should_stop, **acq_kwargs)
    holder["a"] = acq
    return acq, hw, acq.run(), lines


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_normal_run_and_safe_shutdown(self):
        acq, hw, code, lines = run_acq([{"frames": 100}], self.tmp, count=10)
        self.assertEqual(code, 0)
        self.assertEqual(acq.written, 10)
        self.assertEqual(acq.recoveries, 0)
        self.assertEqual(hw.calls[0], "boost_on")
        self.assertEqual(hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertTrue(any("rate" in l and "target" in l for l in lines), "progress lines are printed")
        names = sorted(p.name for p in self.tmp.glob("frame_*.tiff"))
        self.assertEqual([n.rsplit("_", 1)[1] for n in names], ["%06d.tiff" % i for i in range(10)])

    def test_stall_is_recovered_and_numbering_continues(self):
        acq, hw, code, lines = run_acq([{"frames": 5}, {"frames": 100}], self.tmp, count=12)
        self.assertEqual(code, 0)
        self.assertEqual(acq.written, 12)
        self.assertEqual(acq.recoveries, 1)
        i = hw.calls.index("power_cycle")
        self.assertEqual(hw.calls[i - 2:i], ["stop_stream", "triggers_stop"])
        self.assertEqual(hw.calls[i + 1:i + 4], ["camera_setup", "triggers_start", "start_stream"])
        seqs = sorted(int(p.name.rsplit("_", 1)[1].split(".")[0]) for p in self.tmp.glob("frame_*.tiff"))
        self.assertEqual(seqs, list(range(12)))
        log = (self.tmp / "events.log").read_text()
        self.assertIn("stall:", log)
        self.assertIn("camera power cycled; camera is back", log)

    def test_persistent_stall_aborts_with_boost_off(self):
        sessions = [{"frames": 3}] + [{"frames": 0}] * 6
        acq, hw, code, lines = run_acq(sessions, self.tmp, count=50)
        self.assertEqual(code, 3)
        self.assertEqual(acq.recoveries, 3)
        self.assertEqual(hw.calls[-1], "boost_off")
        self.assertIn("triggers_stop", hw.calls[-3:])
        self.assertIn("aborting", (self.tmp / "events.log").read_text())

    def test_recovery_that_loses_the_camera_aborts(self):
        sessions = [{"frames": 3}, {"camera_back": False, "frames": 0}, {"camera_back": False, "frames": 0},
                    {"camera_back": False, "frames": 0}, {"camera_back": False, "frames": 0}]
        acq, hw, code, lines = run_acq(sessions, self.tmp, count=50)
        self.assertEqual(code, 3)
        self.assertEqual(hw.calls[-1], "boost_off")

    def test_camera_never_appears(self):
        acq, hw, code, lines = run_acq([{"frames": 10}], self.tmp, count=5, camera_appears=False)
        self.assertEqual(code, 2)
        self.assertNotIn("triggers_start", hw.calls)
        self.assertEqual(hw.calls[-1], "boost_off")

    def test_stop_request_shuts_down_cleanly(self):
        acq, hw, code, lines = run_acq([{"frames": 100}], self.tmp, stop_after=3)
        self.assertEqual(code, 0)
        self.assertEqual(acq.written, 3)
        self.assertEqual(hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])

    def test_hardware_exception_still_switches_everything_off(self):
        acq, hw, code, lines = run_acq([{"frames": 10}], self.tmp, count=5, fail_setup=True)
        self.assertEqual(code, 1)
        self.assertEqual(hw.calls[-1], "boost_off")
        self.assertIn("failure", (self.tmp / "events.log").read_text())

    def test_keep_triggers_leaves_triggers_and_boost(self):
        clock = FakeClock()
        hw = FakeHardware(clock, [{"frames": 10}])
        acq = acquisition.Acquisition(hw, self.tmp, count=3, clock=clock, out=lambda s: None,
                                      keep_triggers=True, write_frame=lambda p, y, d: p.write_bytes(b"x"))
        self.assertEqual(acq.run(), 0)
        self.assertNotIn("triggers_stop", hw.calls)
        self.assertNotIn("boost_off", hw.calls)

    def test_stall_timeout_scales_with_the_period(self):
        clock = FakeClock()
        slow = acquisition.Acquisition(FakeHardware(clock, []), self.tmp, rate_hz=0.1, clock=clock)
        fast = acquisition.Acquisition(FakeHardware(clock, []), self.tmp, rate_hz=5.0, clock=clock)
        self.assertEqual(slow.stall_s, 30.0)
        self.assertEqual(fast.stall_s, 3.0)


class FakeSensors:
    on_event = None

    def __init__(self, p=10.132, t=19.7, age=0.1):
        self.value = (p, t, age)
        self.started = self.stopped = False

    def start(self): self.started = True
    def stop(self): self.stopped = True
    def snapshot(self, now=None): return self.value


class SensorMetadataTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_with(self, sensors, **kwargs):
        clock = FakeClock()
        hw = FakeHardware(clock, [{"frames": 10}])
        acq = acquisition.Acquisition(hw, self.tmp, count=2, clock=clock, out=lambda s: None,
                                      write_frame=lambda p, y, d: p.write_text(d), sensors=sensors,
                                      **kwargs)
        self.assertEqual(acq.run(), 0)
        return sorted(self.tmp.glob("frame_*.tiff"))

    def test_frames_carry_the_sensor_values(self):
        s = FakeSensors()
        files = self.run_with(s)
        self.assertIn("pressure_dbar=10.132;temperature_c=19.700;sensor_age_s=0.10", files[0].read_text())
        self.assertTrue(s.started and s.stopped)

    def test_frames_show_na_without_sensors(self):
        files = self.run_with(None)
        self.assertIn("pressure_dbar=NA;temperature_c=NA;sensor_age_s=NA", files[0].read_text())

    def test_frames_show_na_when_the_sensors_have_no_reading(self):
        files = self.run_with(FakeSensors(None, None, None))
        self.assertIn("pressure_dbar=NA;temperature_c=NA;sensor_age_s=NA", files[0].read_text())
        self.assertIn("sensors at start", (self.tmp / "events.log").read_text())

    def test_frames_carry_the_system_id(self):
        files = self.run_with(FakeSensors(), system_id="canary-22e5")
        text = files[0].read_text()
        self.assertTrue(text.endswith(";system_id=canary-22e5;orientation=rot180"), text)
        self.assertIn("system ID: canary-22e5", (self.tmp / "events.log").read_text())

    def test_frames_carry_the_auxiliary_data_that_is_set_and_nothing_when_none_is(self):
        files = self.run_with(FakeSensors(), system_id="canary-22e5", aux={"refractive_index": 1.33, "station_id": "ST-07", "note": "dip 3"})
        text = files[0].read_text()
        self.assertIn(";refractive_index=1.33;station_id=ST-07;note=dip 3;system_id=canary-22e5;orientation=rot180", text)
        self.assertIn("auxiliary data: refractive_index=1.33;station_id=ST-07;note=dip 3", (self.tmp / "events.log").read_text())
        for f in files:
            f.unlink()
        files = self.run_with(FakeSensors(), system_id="canary-22e5", aux={"station_id": "", "note": ""})
        self.assertNotIn("station_id", files[0].read_text())
        self.assertNotIn("note=", files[0].read_text())

    def test_frames_record_the_sampling_rate(self):
        self.assertIn(";rate_hz=5;", self.run_with(None)[0].read_text())
        (self.tmp / "slow").mkdir()
        clock = FakeClock()
        acq = acquisition.Acquisition(FakeHardware(clock, [{"frames": 10}]), self.tmp / "slow", count=1, rate_hz=0.5, clock=clock,
                                      out=lambda s: None, write_frame=lambda p, y, d: p.write_text(d))
        self.assertEqual(acq.run(), 0)
        self.assertIn(";rate_hz=0.5;", next((self.tmp / "slow").glob("frame_*.tiff")).read_text())

    def test_laser_duty_is_set_after_the_triggers_start_and_recorded_in_every_frame(self):
        clock = FakeClock()
        (self.tmp / "laser").mkdir()
        hw = FakeHardware(clock, [{"frames": 10}])
        acq = acquisition.Acquisition(hw, self.tmp / "laser", count=2, clock=clock, out=lambda s: None, laser_duty=40.0,
                                      write_frame=lambda p, y, d: p.write_text(d))
        self.assertEqual(acq.run(), 0)
        self.assertLess(hw.calls.index("triggers_start"), hw.calls.index(("laser_set", 40.0)))   # starting the triggers zeroes the PWM
        texts = [f.read_text() for f in sorted((self.tmp / "laser").glob("frame_*.tiff"))]
        self.assertTrue(all(";pixel_um=3;laser_duty_pct=40;laser_pulse_us=5;laser_offset_us=1350;" in t for t in texts), texts)
        self.assertIn("laser: duty 40 %", (self.tmp / "laser" / "events.log").read_text())

    def test_timing_and_exposure_are_recorded_in_every_frame(self):
        clock = FakeClock()
        (self.tmp / "timing").mkdir()
        acq = acquisition.Acquisition(FakeHardware(clock, [{"frames": 10}]), self.tmp / "timing", count=1, clock=clock,
                                      out=lambda s: None, laser_duty=30.0, laser_offset_us=420.0, laser_pulse_us=8.0,
                                      exposure_us=1000, gain=25, write_frame=lambda p, y, d: p.write_text(d))
        self.assertEqual(acq.run(), 0)
        text = next((self.tmp / "timing").glob("frame_*.tiff")).read_text()
        self.assertIn(";laser_duty_pct=30;laser_pulse_us=8;laser_offset_us=420;exposure_us=1000;gain=25;", text)
        self.assertIn("8 us pulse 420 us after each trigger; exposure 1000 us, gain 25", (self.tmp / "timing" / "events.log").read_text())

    def test_default_exposure_is_the_minimum_with_the_laser_on_and_10_ms_without(self):
        self.assertEqual(acquisition.default_exposure_us(0), 10000)
        self.assertEqual(acquisition.default_exposure_us(35), 100)

    def test_the_laser_stays_untouched_by_default(self):
        clock = FakeClock()
        (self.tmp / "nolaser").mkdir()
        hw = FakeHardware(clock, [{"frames": 10}])
        acq = acquisition.Acquisition(hw, self.tmp / "nolaser", count=1, clock=clock, out=lambda s: None,
                                      write_frame=lambda p, y, d: p.write_text(d))
        self.assertEqual(acq.run(), 0)
        self.assertFalse([c for c in hw.calls if isinstance(c, tuple) and c[0] == "laser_set"])
        self.assertIn(";laser_duty_pct=0;", next((self.tmp / "nolaser").glob("frame_*.tiff")).read_text())
        self.assertIn("laser: off", (self.tmp / "nolaser" / "events.log").read_text())

    def test_one_frame_in_n_is_kept_when_the_trigger_is_faster_than_the_sampling_rate(self):
        clock = FakeClock()
        (self.tmp / "dec").mkdir()
        acq = acquisition.Acquisition(FakeHardware(clock, [{"frames": 40}]), self.tmp / "dec", count=3, rate_hz=0.1, keep_every=5,
                                      clock=clock, out=lambda s: None, write_frame=lambda p, y, d: p.write_text(d))
        self.assertEqual(acq.run(), 0)
        files = sorted((self.tmp / "dec").glob("frame_*.tiff"))
        self.assertEqual(len(files), 3)
        self.assertEqual(acq.received, 11)                                    # frames 0, 5 and 10 were kept
        texts = [f.read_text() for f in files]
        self.assertEqual([t.split(";")[0] for t in texts], ["seq=0", "seq=1", "seq=2"])   # numbered by the frames kept
        self.assertTrue(all(";rate_hz=0.1;pixel_um=3;" in t for t in texts))                 # the sensor's pixel pitch is in every frame
        self.assertAlmostEqual(acq.stall_s, 6.0)                              # judged on the 2 s trigger period, not the 10 s sampling period

    def test_frames_show_na_without_a_system_id(self):
        files = self.run_with(FakeSensors())
        self.assertTrue(files[0].read_text().endswith(";system_id=NA;orientation=rot180"))
        self.assertIn("system ID unavailable", (self.tmp / "events.log").read_text())


class StatePublishingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.status = self.tmp / "status.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_state_is_published_while_running_and_removed_at_the_end(self):
        import json
        seen = []
        clock = FakeClock()
        hw = FakeHardware(clock, [{"frames": 20}])

        def write(path, y, desc):
            path.write_bytes(desc.encode())
            if self.status.exists():
                seen.append(json.loads(self.status.read_text()))

        acq = acquisition.Acquisition(hw, self.tmp / "run", count=12, clock=clock, out=lambda s: None,
                                      write_frame=write, system_id="canary-22e5", sensors=FakeSensors(),
                                      status_file=str(self.status), status_interval=1.0)
        self.assertEqual(acq.run(), 0)
        self.assertTrue(seen, "no state was published during the run")
        last = seen[-1]
        self.assertTrue(last["running"])
        self.assertEqual(last["system_id"], "canary-22e5")
        self.assertEqual(last["pressure_dbar"], 10.132)
        self.assertEqual(last["temperature_c"], 19.7)
        self.assertGreater(last["frames"], 0)
        self.assertEqual(last["pid"], os.getpid())
        self.assertFalse(self.status.exists())

    def test_no_state_file_is_written_without_a_path(self):
        run_acq([{"frames": 5}], self.tmp, count=3)
        self.assertEqual([p.name for p in self.tmp.glob("*.json")], [])

    def test_an_unwritable_status_path_does_not_stop_the_run(self):
        clock = FakeClock()
        hw = FakeHardware(clock, [{"frames": 10}])
        lines = []
        acq = acquisition.Acquisition(hw, self.tmp / "run", count=3, clock=clock, out=lines.append,
                                      write_frame=lambda p, y, d: p.write_bytes(d.encode()),
                                      status_file=str(self.tmp / "no-such-dir" / "s.json"))
        self.assertEqual(acq.run(), 0)
        self.assertTrue(any("could not write the status file" in l for l in lines))


class FakeThermal:
    """Stands in for thermal.ThermalGuard: `blocked_at` is a number of written frames after which it blocks (0 = from the start)."""

    def __init__(self, blocked_at=None):
        self.blocked_at, self.acq, self.started, self.stopped, self.event = blocked_at, None, False, False, None

    @property
    def state(self):
        blocked = self.blocked_at is not None and (self.acq.written if self.acq else 0) >= self.blocked_at
        return {"blocked": blocked, "applies": True, "reason": "board 45.0 C is at or above 44 C while docked"}

    def poll_once(self):
        return self.state

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class TemperatureGuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def acq(self, thermal, frames=500, count=None):
        clock = FakeClock()
        self.hw = FakeHardware(clock, [{"frames": frames}])
        self.lines = []
        a = acquisition.Acquisition(self.hw, self.tmp / "run", clock=clock, out=self.lines.append, thermal=thermal, count=count,
                                    write_frame=lambda p, y, d: p.write_bytes(d.encode()), disk_free=lambda path: 50 * 2**30)
        thermal.acq = a
        return a

    def events(self):
        return (self.tmp / "run" / "events.log").read_text()

    def test_it_does_not_start_when_the_guard_blocks(self):
        t = FakeThermal(blocked_at=0)
        a = self.acq(t)
        self.assertEqual(a.run(), acquisition.EXIT_TEMPERATURE)
        self.assertEqual(a.written, 0)
        self.assertNotIn("boost_on", self.hw.calls)              # the camera was never powered
        self.assertIn("not starting: board 45.0 C", self.events())
        self.assertFalse(t.started)

    def test_it_stops_cleanly_when_the_guard_blocks_during_the_run(self):
        t = FakeThermal(blocked_at=20)
        a = self.acq(t)
        self.assertEqual(a.run(), acquisition.EXIT_TEMPERATURE)
        self.assertEqual(a.written, 20)
        self.assertTrue(t.started)
        self.assertTrue(t.stopped)                               # the guard's thread is ended with the run
        self.assertIn("temperature: board 45.0 C", self.events())
        self.assertIn("stopping after 20 frames", self.events())
        self.assertIn("exit status 6", self.events())

    def test_without_a_block_the_run_completes(self):
        t = FakeThermal(blocked_at=None)
        a = self.acq(t, frames=100, count=30)
        self.assertEqual(a.run(), 0)
        self.assertEqual(a.written, 30)
        self.assertTrue(t.stopped)

    def test_no_guard_means_no_limit(self):
        clock = FakeClock()
        hw = FakeHardware(clock, [{"frames": 100}])
        a = acquisition.Acquisition(hw, self.tmp / "run2", clock=clock, out=lambda m: None, count=10,
                                    write_frame=lambda p, y, d: p.write_bytes(d.encode()), disk_free=lambda path: 50 * 2**30)
        self.assertEqual(a.run(), 0)


class StorageGuardTests(unittest.TestCase):
    RESERVE = storage.DEFAULT_RESERVE_BYTES

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def acq(self, disk_free, frames=500, **kw):
        clock = FakeClock()
        self.hw = FakeHardware(clock, [{"frames": frames}])
        self.lines = []
        kw.setdefault("write_frame", lambda p, y, d: p.write_bytes(d.encode()))
        return acquisition.Acquisition(self.hw, self.tmp / "run", clock=clock, out=self.lines.append,
                                       disk_free=disk_free, **kw)

    def events(self):
        return (self.tmp / "run" / "events.log").read_text()

    def test_it_does_not_start_when_the_free_space_is_at_the_reserve(self):
        a = self.acq(lambda path: self.RESERVE)
        self.assertEqual(a.run(), acquisition.EXIT_STORAGE)
        self.assertEqual(a.written, 0)
        self.assertNotIn("boost_on", self.hw.calls)  # the camera was never powered
        self.assertNotIn("start_stream", self.hw.calls)
        self.assertIn("not starting: the free space is at or below the reserve", self.events())

    def test_it_does_not_start_when_less_than_one_frame_fits_above_the_reserve(self):
        a = self.acq(lambda path: self.RESERVE + storage.FRAME_BYTES_ESTIMATE - 1)
        self.assertEqual(a.run(), acquisition.EXIT_STORAGE)

    def test_it_logs_what_the_free_space_can_hold_at_the_start(self):
        a = self.acq(lambda path: self.RESERVE + 1000 * storage.FRAME_BYTES_ESTIMATE, count=3)
        self.assertEqual(a.run(), 0)
        self.assertIn("room for about 1000 images, 3 min at 5.00 Hz", self.events())

    def test_it_stops_cleanly_when_the_free_space_falls_to_the_reserve(self):
        reads = []

        def disk_free(path):
            reads.append(1)
            return 5 * 10 ** 9 if len(reads) < 4 else self.RESERVE  # the start and two checks, then full

        a = self.acq(disk_free)
        self.assertEqual(a.run(), acquisition.EXIT_STORAGE)
        self.assertGreater(a.written, 10)
        self.assertLess(a.written, 100)  # stopped about 6 s in, not at the end of the 500-frame session
        self.assertIn("of the 1024 MB reserve after {} frames; stopping".format(a.written), self.events())
        self.assertEqual(self.hw.calls[-3:], ["stop_stream", "triggers_stop", "boost_off"])
        self.assertIn("finished:", self.events())

    def test_it_stops_one_check_early_so_the_free_space_never_goes_below_the_reserve(self):
        big = lambda p, y, d: p.write_bytes(b"x" * 1_000_000)  # 1 MB frames: 2 s at 5 Hz is about 10 MB
        a = self.acq(lambda path: self.RESERVE + 5 * 10 ** 6, write_frame=big)  # only 5 MB above the reserve
        self.assertEqual(a.run(), acquisition.EXIT_STORAGE)
        self.assertLess(a.written, 15)  # at the first check, about 2 s in
        self.assertIn("within 10 MB of the 1024 MB reserve", self.events())

    def test_it_keeps_going_while_the_free_space_is_well_above_the_reserve(self):
        big = lambda p, y, d: p.write_bytes(b"x" * 1_000_000)
        a = self.acq(lambda path: self.RESERVE + 500 * 10 ** 6, write_frame=big, count=40)
        self.assertEqual(a.run(), 0)
        self.assertEqual(a.written, 40)

    def test_a_write_that_fails_because_the_disk_is_full_ends_the_run_the_same_way(self):
        import errno

        def write(path, y, desc):
            if a.written >= 7:
                raise OSError(errno.ENOSPC, "No space left on device")
            path.write_bytes(desc.encode())

        a = self.acq(lambda path: 10 ** 13, write_frame=write)
        self.assertEqual(a.run(), acquisition.EXIT_STORAGE)
        self.assertEqual(a.written, 7)
        self.assertIn("the disk is full (a write failed after 7 frames)", self.events())
        self.assertEqual(self.hw.calls[-1], "boost_off")

    def test_other_write_errors_are_still_plain_failures(self):
        import errno

        def write(path, y, desc):
            raise OSError(errno.EIO, "Input/output error")

        a = self.acq(lambda path: 10 ** 13, write_frame=write)
        self.assertEqual(a.run(), 1)
        self.assertIn("failure:", self.events())

    def test_the_state_file_carries_the_capacity_from_the_last_frame_size(self):
        import json
        status = self.tmp / "state.json"
        seen = []

        def write(path, y, desc):
            path.write_bytes(b"x" * 1000)  # 1000-byte frames
            if status.exists():
                seen.append(json.loads(status.read_text()))

        room = 600 * storage.FRAME_BYTES_ESTIMATE  # space above the reserve, sized for the start-up estimate
        a = self.acq(lambda path: self.RESERVE + room, write_frame=write, status_file=str(status),
                     status_interval=0.5)
        a.run()
        last = seen[-1]
        self.assertEqual(last["reserve_bytes"], self.RESERVE)
        self.assertEqual(last["free_bytes"], self.RESERVE + room)
        self.assertEqual(last["frame_bytes"], 1000)  # the size of the frames actually written
        self.assertEqual(last["frames_remaining"], room // 1000)
        self.assertAlmostEqual(last["seconds_remaining"], (room // 1000) / 5.0)

    def test_a_log_write_failure_does_not_stop_reporting(self):
        a = self.acq(lambda path: 10 ** 13)

        class Broken:
            def write(self, text):
                raise OSError(28, "No space left on device")

            def flush(self):
                pass

        a._events = Broken()
        a.event("still reported")  # must not raise
        self.assertTrue(any("still reported" in l for l in self.lines))


class RateMonitorTests(unittest.TestCase):
    def test_measures_five_hertz(self):
        m = acquisition.RateMonitor()
        for i in range(12):
            m.add(100 + 0.2 * i)
        self.assertAlmostEqual(m.rate(), 5.0, places=6)

    def test_no_rate_without_two_frames(self):
        m = acquisition.RateMonitor()
        self.assertEqual(m.rate(), 0.0)
        m.add(1.0)
        self.assertEqual(m.rate(), 0.0)


class SavedSettingsTests(unittest.TestCase):
    def test_options_not_given_come_from_the_saved_settings_and_the_ones_given_win(self):
        import argparse
        saved = {"laser_duty": 60.0, "laser_pulse_us": 0.2, "gain": 3}
        a = acquisition.apply_saved_settings(argparse.Namespace(laser_duty=None, laser_pulse_us=None, gain=None), saved)
        self.assertEqual((a.laser_duty, a.laser_pulse_us, a.gain), (60.0, 0.2, 3))
        b = acquisition.apply_saved_settings(argparse.Namespace(laser_duty=0.0, laser_pulse_us=5.0, gain=0), saved)
        self.assertEqual((b.laser_duty, b.laser_pulse_us, b.gain), (0.0, 5.0, 0))      # an explicit 0 (laser off, gain 0) is kept


if __name__ == "__main__":
    unittest.main()
