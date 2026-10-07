"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import errno
import math
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import clock  # noqa: E402

WED = datetime(2026, 10, 7, 17, 21, 29, tzinfo=timezone.utc).timestamp()


class FakeClock:
    def __init__(self, t=1_790_000_000.0):
        self.t = t

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def settime(self, value):
        self.t = value + 0.25  # a quarter of the way into the second


class FakeBus:
    def __init__(self, status=0x80, stuck_osf=False, fail_on=None):
        self.status, self.stuck_osf, self.fail_on = status, stuck_osf, fail_on
        self.regs = bytearray(7)
        self.writes, self.closed = [], False

    def transfer(self, addr, write=b"", read=0):
        assert addr == clock.RTC_ADDR
        if self.fail_on and self.fail_on(write, read):
            raise OSError(errno.EREMOTEIO, "Remote I/O error")
        if read == 0:
            self.writes.append(bytes(write))
            if write[0] == 0x00:
                self.regs[:] = write[1:8]
            elif write[0] == clock.STATUS_REG and not self.stuck_osf:
                self.status = write[1]
            return b""
        if write[0] == clock.STATUS_REG:
            return bytes([self.status])
        return bytes(self.regs)[:read]

    def close(self):
        self.closed = True


class RegisterTests(unittest.TestCase):
    def test_a_known_time_encodes_to_the_expected_bytes(self):
        # Wednesday 2026-10-07 17:21:29: sunday=1 counting gives 4
        self.assertEqual(clock.encode_registers(WED), bytes([0x29, 0x21, 0x17, 4, 0x07, 0x10, 0x26]))

    def test_encode_then_decode_round_trips(self):
        for t in (WED, 1767225600, 1835395200 + 86399, 4102444799,
                  datetime(2028, 2, 29, 23, 59, 59, tzinfo=timezone.utc).timestamp(),
                  datetime(2027, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp()):
            self.assertEqual(clock.decode_registers(clock.encode_registers(t)).timestamp(), int(t))

    def test_the_last_supported_second_is_the_end_of_2099(self):
        self.assertEqual(clock.encode_registers(clock.MAX_UNIX), bytes([0x59, 0x59, 0x23, 5, 0x31, 0x12, 0x99]))

    def test_every_day_of_the_week_matches_the_kernel_convention(self):
        # 2026-10-04 is a Sunday (1) ... 2026-10-10 is a Saturday (7)
        for offset, wday in enumerate(range(1, 8)):
            t = datetime(2026, 10, 4 + offset, 12, 0, 0, tzinfo=timezone.utc).timestamp()
            self.assertEqual(clock.encode_registers(t)[3], wday)

    def test_hours_decode_in_24_hour_mode_ignoring_the_mode_bit(self):
        data = bytearray(clock.encode_registers(WED))
        data[2] |= 0x40  # the 12/24-hour flag is not part of the hour
        self.assertEqual(clock.decode_registers(bytes(data)).hour, 17)

    def test_wrong_length_is_refused(self):
        with self.assertRaises(ValueError):
            clock.decode_registers(bytes(6))


class CheckTimeTests(unittest.TestCase):
    def test_plausible_times_are_accepted(self):
        for t in (clock.MIN_UNIX, WED, 1_800_000_000.123, clock.MAX_UNIX):
            self.assertEqual(clock.check_time(t), float(t))

    def test_implausible_times_are_refused(self):
        for t in (0, 946684800, clock.MIN_UNIX - 1, clock.MAX_UNIX + 1, float("nan"), float("inf"), -1,
                  True, "1800000000", None, [1800000000]):
            with self.assertRaises(ValueError, msg=repr(t)):
                clock.check_time(t)


class SetClockTests(unittest.TestCase):
    def setUp(self):
        self.fc = FakeClock()
        self.bus = FakeBus()
        self.calls = []

    def run_set(self, target=WED, **kw):
        def settime(v):
            self.calls.append(("settime", v))
            self.fc.settime(v)

        def sleep(s):
            self.calls.append(("sleep", round(s, 3)))
            self.fc.sleep(s)

        return clock.set_clock(target, bus_factory=kw.pop("bus_factory", lambda path: self.bus),
                               settime=settime, clock=self.fc.now, sleep=sleep, **kw)

    def test_the_system_clock_is_set_first_then_the_rtc_on_the_next_second(self):
        r = self.run_set()
        self.assertEqual(self.calls[0], ("settime", WED))
        self.assertEqual(self.calls[1], ("sleep", 0.75))  # from .25 into the second to the boundary
        target = math.floor(WED) + 1
        self.assertEqual(self.bus.writes[0], bytes([0x00]) + clock.encode_registers(target))
        self.assertTrue(self.bus.closed)
        self.assertIsNone(r["rtc_error"])
        self.assertEqual(r["rtc_unix"], target)
        self.assertEqual(r["system_after_unix"], WED + 0.25)
        self.assertEqual(r["system_before_unix"], 1_790_000_000.0)

    def test_the_oscillator_stop_flag_is_cleared_and_other_status_bits_are_kept(self):
        self.bus.status = 0x80 | 0x08 | 0x01  # OSF, EN32kHz and alarm 1 flag
        r = self.run_set()
        self.assertEqual(self.bus.status, 0x09)
        self.assertEqual(self.bus.writes[1], bytes([clock.STATUS_REG, 0x09]))
        self.assertTrue(r["oscillator_flag_cleared"])

    def test_a_flag_that_will_not_clear_is_reported(self):
        self.bus = FakeBus(status=0x80, stuck_osf=True)
        r = self.run_set()
        self.assertFalse(r["oscillator_flag_cleared"])
        self.assertIn("did not clear", r["rtc_error"])

    def test_an_implausible_time_is_refused_before_anything_is_touched(self):
        with self.assertRaises(ValueError):
            self.run_set(target=12345)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.bus.writes, [])

    def test_no_permission_is_a_clear_error_and_the_rtc_is_left_alone(self):
        def settime(v):
            raise PermissionError(errno.EPERM, "Operation not permitted")

        with self.assertRaises(clock.ClockError) as ctx:
            clock.set_clock(WED, bus_factory=lambda p: self.bus, settime=settime, clock=self.fc.now,
                            sleep=self.fc.sleep)
        self.assertIn("CAP_SYS_TIME", str(ctx.exception))
        self.assertEqual(self.bus.writes, [])

    def test_a_missing_rtc_is_reported_but_the_system_clock_stays_set(self):
        def no_bus(path):
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", path)

        r = self.run_set(bus_factory=no_bus)
        self.assertIn("/dev/i2c-2", r["rtc_error"])
        self.assertIsNone(r["rtc_unix"])
        self.assertEqual(self.fc.t, WED + 0.25)

    def test_an_rtc_that_does_not_answer_is_reported_and_the_bus_is_closed(self):
        self.bus = FakeBus(fail_on=lambda w, r: bool(w) and w[0] == 0x00 and r == 0 and len(w) > 1)
        r = self.run_set()
        self.assertIn("no response", r["rtc_error"])
        self.assertTrue(self.bus.closed)

    def test_a_readback_far_from_the_system_clock_is_reported(self):
        real = self.bus.transfer

        def skewed(addr, write=b"", read=0):
            out = real(addr, write, read)
            if read == 7:  # report the time registers as an hour behind
                return clock.encode_registers(WED - 3600)
            return out

        self.bus.transfer = skewed
        r = self.run_set()
        self.assertIn("reads back", r["rtc_error"])


if __name__ == "__main__":
    unittest.main()
