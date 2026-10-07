"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Setting the instrument's clock (issue #27). The instrument runs and records UTC
throughout. `set_clock()` sets the system clock, then writes the same time into the
DS3231 RTC over I2C and clears its oscillator-stop flag (status register 0x0f,
bit 7), which is what makes `canary-rtc load` trust the chip at the next boot.

It needs no root: the web service runs as the canary user with
AmbientCapabilities=CAP_SYS_TIME (clock_settime) and the user is in the i2c group
(the RTC device nodes are root-only, so the chip is written through the I2C bus, as
the sensors are). The time comes from the browser; this module only checks it is
plausible.

The RTC is written on a second boundary, so it is as close to the system clock as
the I2C transfer allows (milliseconds).
"""
import math
import time
from datetime import datetime, timezone

from sensors import I2CBus, describe_error

RTC_ADDR = 0x68
STATUS_REG = 0x0F
OSF_BIT = 0x80
MIN_UNIX = 1767225600   # 2026-01-01 00:00:00 UTC: before the project existed
MAX_UNIX = 4102444799   # 2099-12-31 23:59:59 UTC: the DS3231 holds years 2000-2099
MAX_READBACK_DIFF_S = 2.0


class ClockError(Exception):
    """The system clock could not be set."""


def _bcd(n):
    return ((n // 10) << 4) | (n % 10)


def _unbcd(b):
    return (b >> 4) * 10 + (b & 0x0F)


def encode_registers(unix_seconds):
    """The seven DS3231 time registers (seconds .. year) for a whole UTC second: 24-hour
    mode, day of week 1-7 counted from Sunday as the kernel's rtc-ds1307 does."""
    t = datetime.fromtimestamp(int(unix_seconds), timezone.utc)
    wday = (t.weekday() + 1) % 7 + 1
    return bytes([_bcd(t.second), _bcd(t.minute), _bcd(t.hour), wday, _bcd(t.day), _bcd(t.month),
                  _bcd(t.year - 2000)])


def decode_registers(data):
    """The UTC datetime held in seven time registers."""
    if len(data) != 7:
        raise ValueError("expected 7 bytes")
    return datetime(2000 + _unbcd(data[6]), _unbcd(data[5] & 0x1F), _unbcd(data[4]), _unbcd(data[2] & 0x3F),
                    _unbcd(data[1] & 0x7F), _unbcd(data[0] & 0x7F), tzinfo=timezone.utc)


def check_time(unix_time):
    """The time as a float, or ValueError if it is not a plausible UTC time."""
    if isinstance(unix_time, bool) or not isinstance(unix_time, (int, float)):
        raise ValueError("the time must be a number of seconds since 1970")
    t = float(unix_time)
    if not math.isfinite(t) or not MIN_UNIX <= t <= MAX_UNIX:
        raise ValueError("the time is outside 2026-01-01 to 2099-12-31 UTC")
    return t


def set_clock(unix_time, bus_factory=I2CBus, bus_path="/dev/i2c-2", settime=None, clock=time.time,
              sleep=time.sleep):
    """Set the system clock to `unix_time` (UTC seconds), then the RTC.

    Returns a dict with the system time before and after and the RTC read back. Raises
    ValueError for an implausible time and ClockError if the system clock could not be set.
    A failure on the RTC alone does not raise: it is reported as `rtc_error`, because the
    system clock is already set by then."""
    t = check_time(unix_time)
    settime = settime or (lambda v: time.clock_settime(time.CLOCK_REALTIME, v))
    before = clock()
    try:
        settime(t)
    except PermissionError:
        raise ClockError("no permission to set the system clock (the service needs CAP_SYS_TIME)")
    except OSError as exc:
        raise ClockError("the system clock could not be set: {}".format(exc.strerror or exc))
    result = {"system_before_unix": before, "system_after_unix": clock(), "rtc_unix": None, "rtc_error": None,
              "oscillator_flag_cleared": False}
    try:
        bus = bus_factory(bus_path)
        try:
            target = math.floor(clock()) + 1
            wait = target - clock()
            if wait > 0:
                sleep(wait)
            bus.transfer(RTC_ADDR, bytes([0x00]) + encode_registers(target))
            status = bus.transfer(RTC_ADDR, bytes([STATUS_REG]), 1)[0]
            bus.transfer(RTC_ADDR, bytes([STATUS_REG, status & ~OSF_BIT & 0xFF]))
            after = bus.transfer(RTC_ADDR, bytes([STATUS_REG]), 1)[0]
            result["oscillator_flag_cleared"] = not after & OSF_BIT
            rtc = decode_registers(bus.transfer(RTC_ADDR, b"\x00", 7)).timestamp()
        finally:
            bus.close()
        result["rtc_unix"] = rtc
        diff = abs(rtc - clock())
        if diff > MAX_READBACK_DIFF_S:
            result["rtc_error"] = "the RTC reads back {:.1f} s from the system clock".format(diff)
        elif not result["oscillator_flag_cleared"]:
            result["rtc_error"] = "the RTC's oscillator-stop flag did not clear"
    except Exception as exc:
        result["rtc_error"] = describe_error(exc) if isinstance(exc, OSError) else str(exc)
    return result
