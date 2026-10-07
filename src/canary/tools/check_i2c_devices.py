#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Wiring check for the I2C devices on CANARY's shared sensor bus (I2C2,
P1.26 SDA / P1.28 SCL): the DS3231 RTC (0x68), Bar30 pressure sensor
(0x76) and Celsius temperature sensor (0x77). Meant for assembly and
troubleshooting: it says which devices answer, reads one value from each,
and points at the likely wiring fault when one doesn't.

Each device is probed with a real command, not a bare read. The Bar30 and
Celsius sensors ignore a bare read, so `i2cdetect -r` can't see them, and
this controller doesn't support the quick-write probe `i2cdetect` otherwise
falls back on. Needs no extra packages.

Run on the board itself:
    python3 check_i2c_devices.py
    python3 check_i2c_devices.py --bus 2
Exits 0 if every device answered and read back sensibly, 1 otherwise.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sensors import Bar30, Celsius, I2CBus, describe_error  # noqa: E402


def read_rtc(bus, addr=0x68):
    r = bus.transfer(addr, b"\x00", 19)
    bcd = lambda v: (v >> 4) * 10 + (v & 0x0F)
    sec, mins, hrs = bcd(r[0] & 0x7F), bcd(r[1] & 0x7F), bcd(r[2] & 0x3F)
    day, mon, yr = bcd(r[4] & 0x3F), bcd(r[5] & 0x1F), 2000 + bcd(r[6])
    if not (sec < 60 and mins < 60 and hrs < 24 and 1 <= day <= 31 and 1 <= mon <= 12):
        raise ValueError("answers, but the time registers hold nonsense")
    return f"{yr:04d}-{mon:02d}-{day:02d} {hrs:02d}:{mins:02d}:{sec:02d}", bool(r[0x0F] & 0x80)


def main():
    ap = argparse.ArgumentParser(description="Check the I2C sensors and RTC are wired up.")
    ap.add_argument("--bus", type=int, default=2, help="I2C bus number (default 2)")
    args = ap.parse_args()

    dev = f"/dev/i2c-{args.bus}"
    try:
        bus = I2CBus(dev)
    except FileNotFoundError:
        sys.exit(f"{dev} doesn't exist: is the I2C bus enabled? (the board's default device tree enables bus 2)")
    except PermissionError:
        sys.exit(f"No permission to open {dev}: run as a user in the 'i2c' group, or with sudo")

    results = []  # (name, addr, ok, text)

    def check(name, addr, fn):
        try:
            results.append((name, addr, True, fn()))
        except (OSError, ValueError) as e:
            results.append((name, addr, False, describe_error(e)))

    def rtc():
        t, osf = read_rtc(bus)
        return f"{t}" + ("  (oscillator-stop flag set: time not trusted, battery flat or never set)" if osf else "")

    check("DS3231 RTC", 0x68, rtc)
    check("Bar30 pressure sensor", 0x76, lambda: "%.1f mbar, %.2f C" % Bar30(bus).read())
    check("Celsius temperature sensor", 0x77, lambda: "%.2f C" % Celsius(bus).read())
    bus.close()

    print(f"I2C bus {args.bus} ({dev}), SDA P1.26 / SCL P1.28\n")
    for name, addr, ok, text in results:
        print(f"[{' OK ' if ok else 'FAIL'}] {name} (0x{addr:02x}): {text}")

    failed = [r for r in results if not r[2]]
    if failed:
        print()
        if len(failed) == len(results):
            print("Nothing answered. Check, in order: 3.3 V and GND at the device end of each\n"
                  "cable; SDA on P1.26 and SCL on P1.28 (try swapping the pair if unsure);\n"
                  "pull-up resistors on the bus (10k to 3.3 V; the RTC breakout has them).")
        else:
            ok_names = ", ".join(r[0] for r in results if r[2])
            print(f"The bus works ({ok_names} answered), so the fault is in the connection of\n"
                  "the device(s) marked FAIL: check its SDA/SCL wires (swapped or not\n"
                  "making contact), its 3.3 V/GND, and its cable and connector.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
