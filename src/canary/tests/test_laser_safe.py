# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the laser safe state: the current-set PWM is zeroed, and the PRU and boost are left to a process that holds the
camera lock. Fake sysfs trees; nothing touches the board. Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_lock  # noqa: E402
import hardware  # noqa: E402


def fake_pwm(root, duty="5000", enable="1"):
    d = Path(root) / "pwmchip1" / "pwm0"
    d.mkdir(parents=True)
    (d / "duty_cycle").write_text(duty)
    (d / "enable").write_text(enable)
    (d / "period").write_text("10000")
    return d


class TestLaserCurrentPwm(unittest.TestCase):
    def test_zero_sets_duty_and_enable_to_zero(self):
        with tempfile.TemporaryDirectory() as root:
            d = fake_pwm(root)
            pwm = hardware.LaserCurrentPwm(pwm_dir=root)
            self.assertTrue(pwm.exported())
            self.assertEqual(pwm.state(), "duty 5000 ns, enabled 1")
            self.assertTrue(pwm.zero())
            self.assertEqual((d / "duty_cycle").read_text(), "0")
            self.assertEqual((d / "enable").read_text(), "0")
            self.assertEqual((d / "period").read_text(), "10000")  # only duty and enable are touched

    def test_not_exported_is_already_safe(self):
        with tempfile.TemporaryDirectory() as root:
            pwm = hardware.LaserCurrentPwm(pwm_dir=root)
            self.assertFalse(pwm.exported())
            self.assertTrue(pwm.zero())
            self.assertEqual(pwm.state(), "not exported")

    def test_unwritable_channel_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as root:
            d = fake_pwm(root)
            (d / "duty_cycle").unlink()
            (d / "duty_cycle").mkdir()  # writing to a directory fails with OSError
            pwm = hardware.LaserCurrentPwm(pwm_dir=root)
            self.assertFalse(pwm.zero())
            self.assertEqual((d / "enable").read_text(), "0")  # the other write is still tried


class TestSafeState(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lock_path = os.path.join(self.tmp.name, "camera.lock")
        self.pwm_root = os.path.join(self.tmp.name, "pwm")
        self.pwm = fake_pwm(self.pwm_root)
        patcher = mock.patch.object(hardware, "PWM_DIR", Path(self.pwm_root))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_free_lock_zeroes_pwm_and_stops_pru_and_boost(self):
        with mock.patch.object(hardware.Pru, "park", return_value=True) as park, \
                mock.patch.object(hardware.Pru, "state", return_value="offline"), \
                mock.patch.object(hardware, "Boost") as boost:
            lines, ok = hardware.safe_state(lock_path=self.lock_path)
        self.assertTrue(ok)
        self.assertEqual((self.pwm / "duty_cycle").read_text(), "0")
        park.assert_called_once()
        self.assertTrue(any("outputs forced low" in x for x in lines))
        boost.return_value.off.assert_called_once()
        self.assertTrue(any("boost: off" in x for x in lines))

    def test_held_lock_zeroes_pwm_but_leaves_pru_and_boost(self):
        holder = camera_lock.CameraLock("acquisition test", path=self.lock_path).acquire()
        self.addCleanup(holder.release)
        with mock.patch.object(hardware.Pru, "park") as park, mock.patch.object(hardware, "Boost") as boost:
            lines, ok = hardware.safe_state(lock_path=self.lock_path)
        self.assertTrue(ok)
        self.assertEqual((self.pwm / "duty_cycle").read_text(), "0")
        park.assert_not_called()
        boost.assert_not_called()
        self.assertTrue(any("acquisition test" in x for x in lines))

    def test_boost_failure_does_not_hide_the_pwm_result(self):
        with mock.patch.object(hardware.Pru, "park", return_value=True), \
                mock.patch.object(hardware.Pru, "state", return_value="offline"), \
                mock.patch.object(hardware, "Boost", side_effect=RuntimeError("busy")):
            lines, ok = hardware.safe_state(lock_path=self.lock_path)
        self.assertTrue(ok)
        self.assertTrue(any("could not be switched off" in x for x in lines))


class TestPark(unittest.TestCase):
    """A stopped PRU keeps its outputs as they were, so parking loads the outputs-low firmware first and then stops."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pru = hardware.Pru()
        self.pru.park_firmware = Path(self.tmp.name) / "plus_low.out"
        self.calls = []
        self.pru.stop = lambda: self.calls.append("stop")
        patcher = mock.patch.object(hardware.time, "sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_fake(self, cmd, **kw):
        self.calls.append(("load", cmd[2]))
        return mock.Mock(returncode=0)

    def test_loads_the_parking_firmware_then_stops(self):
        self.pru.park_firmware.write_bytes(b"x")
        with mock.patch.object(hardware.subprocess, "run", side_effect=self.run_fake):
            self.assertTrue(self.pru.park())
        self.assertEqual(self.calls, [("load", str(self.pru.park_firmware)), "stop"])

    def test_missing_firmware_still_stops_and_says_so(self):
        with mock.patch.object(hardware.subprocess, "run", side_effect=self.run_fake):
            self.assertFalse(self.pru.park())
        self.assertEqual(self.calls, ["stop"])

    def test_load_failure_still_stops_and_says_so(self):
        self.pru.park_firmware.write_bytes(b"x")
        err = hardware.subprocess.CalledProcessError(1, "bash")
        with mock.patch.object(hardware.subprocess, "run", side_effect=err):
            self.assertFalse(self.pru.park())
        self.assertEqual(self.calls, ["stop"])


class TestHardwareTriggers(unittest.TestCase):
    def test_stopping_and_starting_the_triggers_zero_the_pwm_first(self):
        with tempfile.TemporaryDirectory() as root:
            d = fake_pwm(root)
            with mock.patch.object(hardware, "PWM_DIR", Path(root)), mock.patch.object(hardware.Pru, "park") as park:
                hw = hardware.Hardware(use_boost=False, load_firmware=False)
                hw.triggers_stop()
                self.assertEqual((d / "duty_cycle").read_text(), "0")
                (d / "duty_cycle").write_text("7000")
                hw.triggers_start()
                self.assertEqual((d / "duty_cycle").read_text(), "0")
            park.assert_called_once()


if __name__ == "__main__":
    unittest.main()
