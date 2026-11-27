"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The status LEDs (issue #35): the state-to-pattern mapping, and writing the patterns to the LEDs' sysfs files.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import leds  # noqa: E402


def status(**kw):
    st = {"battery_mv": 4000, "camera_busy": False, "wifi": {"ssid": "CANARY-22E5", "clients": 0},
          "acquisition": {"running": False, "holder": None}, "capacity": {"frames": 1000}}
    st.update(kw)
    return st


def sampling(hz=5.0, **extra):
    a = {"running": True, "holder": "acquisition (pid 1)", "frames": 10, "target_hz": hz, "recoveries": 0, "stale": False}
    a.update(extra)
    return status(camera_busy=True, acquisition=a)


class PatternTests(unittest.TestCase):
    def test_an_idle_instrument_has_only_the_wifi_light(self):
        self.assertEqual(leds.patterns(status()), {2: leds.OFF, 3: leds.ON, 4: leds.OFF})

    def test_the_camera_light_shows_sampling_and_other_camera_use(self):
        self.assertEqual(leds.patterns(sampling(5.0))[2], leds.ON)
        self.assertEqual(leds.patterns(sampling(2.0))[2], leds.ON)
        for hz in (1.0, 0.5, 0.1):
            self.assertEqual(leds.patterns(sampling(hz))[2], leds.PER_FRAME, hz)
        self.assertEqual(leds.patterns(status(camera_busy=True, acquisition={"running": False, "holder": "live preview (pid 5)"}))[2],
                         leds.SLOW)

    def test_the_camera_light_blinks_while_sampling_at_boot_is_pending_and_changes_when_sampling_starts(self):
        waiting = status(autostart={"enabled": True, "state": "waiting"})
        self.assertEqual(leds.patterns(waiting)[2], leds.SLOW)                                   # booted, about to start
        self.assertEqual(leds.patterns(status(camera_busy=True, autostart={"state": "started"}))[2], leds.SLOW)   # camera starting
        for hz, pattern in ((5.0, leds.ON), (1.0, leds.PER_FRAME), (0.1, leds.PER_FRAME)):
            st = sampling(hz)
            st["autostart"] = {"enabled": True, "state": "started"}
            self.assertEqual(leds.patterns(st)[2], pattern, hz)                                 # ready: solid or a flash per frame
        self.assertEqual(leds.patterns(status(autostart={"enabled": False, "state": "off"}))[2], leds.OFF)
        self.assertEqual(leds.patterns(status(autostart={"enabled": True, "state": "failed", "error": "x"}))[2], leds.OFF)

    def test_the_camera_light_blinks_until_the_first_frame_has_arrived(self):
        self.assertEqual(leds.patterns(sampling(5.0, frames=0))[2], leds.SLOW)
        self.assertEqual(leds.patterns(sampling(0.1, frames=0))[2], leds.SLOW)
        self.assertEqual(leds.patterns(sampling(0.1, frames=1))[2], leds.PER_FRAME)

    def test_the_wifi_light_shows_the_access_point_and_a_connected_client(self):
        self.assertEqual(leds.patterns(status(wifi=None))[3], leds.OFF)
        self.assertEqual(leds.patterns(status(wifi={"ssid": "x", "clients": 0}))[3], leds.ON)
        self.assertEqual(leds.patterns(status(wifi={"ssid": "x", "clients": 2}))[3], leds.FAST)

    def test_the_warning_light(self):
        self.assertEqual(leds.patterns(status(battery_mv=3599))[4], leds.SLOW)
        self.assertEqual(leds.patterns(status(battery_mv=3600))[4], leds.OFF)
        self.assertEqual(leds.patterns(status(battery_mv=None))[4], leds.OFF)            # no reading is not a warning
        self.assertEqual(leds.patterns(sampling(recoveries=1))[4], leds.VERY_FAST)       # the camera stalled and was recovered
        self.assertEqual(leds.patterns(sampling(stale=True))[4], leds.VERY_FAST)         # the run's state has stopped updating
        self.assertEqual(leds.patterns(status(capacity={"frames": 0}))[4], leds.VERY_FAST)   # storage reserve reached
        self.assertEqual(leds.patterns(sampling(recoveries=1), )[4], leds.VERY_FAST)
        self.assertEqual(leds.patterns(status(pmic_irq="dead"))[4], leds.VERY_FAST)      # the reed switch does not work (#39)
        self.assertEqual(leds.patterns(status(pmic_irq="ok"))[4], leds.OFF)
        self.assertEqual(leds.patterns(status(battery_mv=3000, shutting_down=True))[4], leds.ON)
        low_and_fault = leds.patterns(sampling(recoveries=2) | {"battery_mv": 3300})
        self.assertEqual(low_and_fault[4], leds.VERY_FAST)                               # a fault outranks a low battery

    def test_dark_while_sampling_keeps_only_faults_visible(self):
        quiet = leds.patterns(sampling(), dark_while_sampling=True)
        self.assertEqual(quiet, {2: leds.OFF, 3: leds.OFF, 4: leds.OFF})
        self.assertEqual(leds.patterns(sampling(recoveries=1), dark_while_sampling=True)[4], leds.VERY_FAST)
        self.assertEqual(leds.patterns(status(), dark_while_sampling=True)[3], leds.ON)  # not sampling: as normal
        low = leds.patterns(sampling() | {"battery_mv": 3300}, dark_while_sampling=True)
        self.assertEqual(low[4], leds.OFF)                                                # even the low-battery blink is dark by choice


class FakeCollector:
    def __init__(self, st):
        self.st = st

    def collect(self):
        return self.st


class SysfsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        for name in leds.NAMES.values():
            d = self.base / name
            d.mkdir()
            for f, v in (("trigger", "mmc1"), ("brightness", "0"), ("delay_on", ""), ("delay_off", "")):
                (d / f).write_text(v)
        self.state = self.base / "state.json"
        self.now = [100.0]
        self.collector = FakeCollector(status())
        self.l = leds.Leds(self.collector, self.base, clock=lambda: self.now[0], state_file=str(self.state),
                            autostart_file=str(self.base / "autostart.json"))

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, n, name):
        return (self.base / leds.NAMES[n] / name).read_text()

    def test_solid_blinking_and_off_are_written_to_the_leds(self):
        self.collector.st = status(wifi={"ssid": "x", "clients": 1}, battery_mv=3000)
        self.l.step()
        for n in (2, 3, 4):
            self.assertEqual(self.read(n, "trigger"), "none")                      # the daemon drives brightness itself
        self.assertEqual(self.read(2, "brightness"), "0")
        self.assertEqual(self.read(3, "brightness"), "1")                         # a blink starts lit
        self.collector.st = sampling(5.0)
        self.l.step()
        self.assertEqual(self.read(2, "brightness"), "1")

    def test_the_published_autostart_state_makes_the_camera_light_blink_unless_it_is_stale(self):
        f = self.base / "autostart.json"
        f.write_text(json.dumps({"state": "waiting"}))
        os.utime(f, (100.0, 100.0))
        self.now[0] = 105.0
        self.assertEqual(self.l.step()[2], leds.SLOW)
        self.now[0] = 100.0 + leds.AUTOSTART_STALE_S + 1                            # the web service never finished the wait
        self.assertEqual(self.l.step()[2], leds.OFF)
        f.write_text(json.dumps({"state": "started"}))
        self.assertEqual(self.l.step()[2], leds.OFF)
        f.write_text("not json")
        self.assertEqual(self.l.step()[2], leds.OFF)

    def test_a_blink_toggles_with_the_right_on_and_off_times(self):
        self.collector.st = status(wifi={"ssid": "x", "clients": 1})               # fast: 250 ms on, 250 ms off
        self.l.step()
        seen = []
        for _ in range(26):                                                       # 1.3 s in 50 ms ticks
            self.now[0] += 0.05
            self.l.tick()
            seen.append(self.read(3, "brightness"))
        self.assertEqual("".join(seen).replace("1", "#").replace("0", "."), "####.....#####.....#####..")
        self.collector.st = status(wifi=None, battery_mv=3000)                    # slow warning: 500 ms on, 500 ms off
        self.l.step()
        self.assertEqual(self.read(3, "brightness"), "0")

    def test_it_writes_only_when_a_pattern_changes(self):
        self.l.step()
        (self.base / leds.NAMES[3] / "brightness").write_text("changed by someone else")
        self.l.step()
        self.assertEqual(self.read(3, "brightness"), "changed by someone else")   # unchanged pattern: not rewritten

    def test_one_flash_per_frame_at_a_slow_rate(self):
        run = self.base / "run"
        run.mkdir()
        self.collector.st = sampling(0.5, output_dir=str(run))
        self.l.step()
        self.assertTrue(self.l.per_frame())
        self.l.look_for_frames()
        self.assertEqual(self.read(2, "brightness"), "0")                           # no new frame yet
        (run / "frame_1.tiff").write_bytes(b"x")                                    # a frame is written: the folder changes
        os.utime(run, ns=(1, 10 ** 18))
        self.l.look_for_frames()
        self.assertEqual(self.read(2, "brightness"), "1")                           # flash on
        self.now[0] += leds.FLASH_S + 0.01
        self.l.tick()
        self.assertEqual(self.read(2, "brightness"), "0")                           # and off again
        self.l.look_for_frames()
        self.assertEqual(self.read(2, "brightness"), "0")                           # the same state does not flash twice

    def test_the_run_folder_is_found_from_the_state_file_if_the_status_does_not_name_it(self):
        run = self.base / "run2"
        run.mkdir()
        self.state.write_text(json.dumps({"output_dir": str(run)}))
        self.collector.st = sampling(1.0)
        self.l.step()
        self.l.look_for_frames()
        os.utime(run, ns=(1, 10 ** 18))
        self.l.look_for_frames()
        self.assertEqual(self.read(2, "brightness"), "1")

    def test_the_leds_go_back_to_the_kernel_defaults(self):
        self.collector.st = status(battery_mv=3000)
        self.l.step()
        self.l.restore()
        self.assertEqual([self.read(n, "trigger") for n in (2, 3, 4)], ["mmc1", "activity", "none"])

    def test_a_missing_state_file_is_not_an_error(self):
        self.collector.st = sampling(1.0)
        self.l.step()
        self.l.look_for_frames()

    def test_the_battery_can_be_overridden_to_see_the_warning(self):
        self.l.battery_override = 3300
        self.assertEqual(self.l.step()[4], leds.SLOW)

    def test_the_config_file(self):
        p = self.base / "leds.conf"
        p.write_text("# c\nDARK_WHILE_SAMPLING = 1  # in the housing\n")
        self.assertEqual(leds.load_config(p)["DARK_WHILE_SAMPLING"], "1")
        self.assertEqual(leds.load_config(self.base / "missing")["DARK_WHILE_SAMPLING"], "0")


class ThermalLedTests(unittest.TestCase):
    def test_a_temperature_block_on_the_dock_is_a_fault_on_the_warning_led(self):
        self.assertEqual(leds.patterns(status(thermal={"blocked": True}))[4], leds.VERY_FAST)
        self.assertEqual(leds.patterns(status(thermal={"blocked": False}))[4], leds.OFF)
        self.assertEqual(leds.patterns(status())[4], leds.OFF)


if __name__ == "__main__":
    unittest.main()
