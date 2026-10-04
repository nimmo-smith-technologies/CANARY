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
import ctypes
import errno
import fcntl
import os
import sys
import time

I2C_RDWR = 0x0707
I2C_M_RD = 0x0001


class I2cMsg(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16),
                ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_uint8))]


class I2cRdwrData(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(I2cMsg)), ("nmsgs", ctypes.c_uint32)]


def transfer(fd, addr, write=b"", read=0):
    """One I2C transaction: optional write, then optional read (repeated
    start between them). Returns the bytes read. Raises OSError on failure
    (errno 121, EREMOTEIO, means nothing acknowledged the address)."""
    msgs = []
    keep = []
    if write:
        wbuf = (ctypes.c_uint8 * len(write))(*write)
        keep.append(wbuf)
        msgs.append(I2cMsg(addr, 0, len(write), ctypes.cast(wbuf, ctypes.POINTER(ctypes.c_uint8))))
    rbuf = None
    if read:
        rbuf = (ctypes.c_uint8 * read)()
        keep.append(rbuf)
        msgs.append(I2cMsg(addr, I2C_M_RD, read, ctypes.cast(rbuf, ctypes.POINTER(ctypes.c_uint8))))
    arr = (I2cMsg * len(msgs))(*msgs)
    data = I2cRdwrData(arr, len(msgs))
    fcntl.ioctl(fd, I2C_RDWR, data)
    return bytes(rbuf) if rbuf else b""


def why(e):
    if isinstance(e, OSError) and e.errno == errno.EREMOTEIO:
        return "no response (nothing acknowledged the address)"
    return f"bus error: {e}"


def crc4_ms5837(words):
    """CRC-4 over the 7 PROM words of an MS5837 (datasheet algorithm)."""
    n = list(words) + [0]
    n[0] &= 0x0FFF
    rem = 0
    for cnt in range(16):
        rem ^= (n[cnt >> 1] & 0x00FF) if cnt % 2 else (n[cnt >> 1] >> 8)
        for _ in range(8):
            rem = ((rem << 1) ^ 0x3000) if rem & 0x8000 else (rem << 1)
            rem &= 0xFFFF
    return (rem >> 12) & 0xF


def read_bar30(fd, addr=0x76):
    transfer(fd, addr, b"\x1e")  # reset
    time.sleep(0.02)
    c = []
    for reg in range(0xA0, 0xAE, 2):  # 7 words; 0xAE isn't used on this chip
        c.append(int.from_bytes(transfer(fd, addr, bytes([reg]), 2), "big"))
    if crc4_ms5837(c) != c[0] >> 12:
        raise ValueError("calibration PROM checksum failed (flaky connection?)")
    c1, c2, c3, c4, c5, c6 = c[1:7]

    def adc(cmd):
        transfer(fd, addr, bytes([cmd]))
        time.sleep(0.025)
        return int.from_bytes(transfer(fd, addr, b"\x00", 3), "big")

    d1 = adc(0x4A)  # pressure, OSR 8192
    d2 = adc(0x5A)  # temperature, OSR 8192
    dt = d2 - c5 * 256
    temp = 2000 + dt * c6 // 8388608
    off = c2 * 65536 + c4 * dt // 128
    sens = c1 * 32768 + c3 * dt // 256
    if temp < 2000:  # second-order compensation, as in the datasheet
        ti = 3 * dt * dt // 8589934592
        offi = 3 * (temp - 2000) ** 2 // 2
        sensi = 5 * (temp - 2000) ** 2 // 8
        if temp < -1500:
            offi += 7 * (temp + 1500) ** 2
            sensi += 4 * (temp + 1500) ** 2
    else:
        ti = 2 * dt * dt // 137438953472
        offi = (temp - 2000) ** 2 // 16
        sensi = 0
    p = ((d1 * (sens - sensi) // 2097152 - (off - offi)) // 8192) / 10.0  # mbar
    return p, (temp - ti) / 100.0


def read_celsius(fd, addr=0x77):
    transfer(fd, addr, b"\x1e")  # reset
    time.sleep(0.02)
    prom = [transfer(fd, addr, bytes([reg]), 2) for reg in range(0xA0, 0xB0, 2)]
    if sum(b for w in prom for b in w) % 256:
        raise ValueError("calibration PROM checksum failed (flaky connection?)")
    k0, k1, k2, k3, k4 = (int.from_bytes(prom[i], "big") for i in (5, 4, 3, 2, 1))
    transfer(fd, addr, b"\x48")
    time.sleep(0.015)
    a = int.from_bytes(transfer(fd, addr, b"\x00", 3), "big") / 256.0
    return (-2 * k4 * 1e-21 * a ** 4 + 4 * k3 * 1e-16 * a ** 3 - 2 * k2 * 1e-11 * a ** 2
            + k1 * 1e-6 * a - 1.5 * k0 * 1e-2)


def read_rtc(fd, addr=0x68):
    r = transfer(fd, addr, b"\x00", 19)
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
        fd = os.open(dev, os.O_RDWR)
    except FileNotFoundError:
        sys.exit(f"{dev} doesn't exist: is the I2C bus enabled? (the board's default device tree enables bus 2)")
    except PermissionError:
        sys.exit(f"No permission to open {dev}: run as a user in the 'i2c' group, or with sudo")

    results = []  # (name, addr, ok, text)

    def check(name, addr, fn):
        try:
            results.append((name, addr, True, fn()))
        except (OSError, ValueError) as e:
            results.append((name, addr, False, why(e) if isinstance(e, OSError) else str(e)))

    def rtc():
        t, osf = read_rtc(fd)
        return f"{t}" + ("  (oscillator-stop flag set: time not trusted, battery flat or never set)" if osf else "")

    check("DS3231 RTC", 0x68, rtc)
    check("Bar30 pressure sensor", 0x76, lambda: "%.1f mbar, %.2f C" % read_bar30(fd))
    check("Celsius temperature sensor", 0x77, lambda: "%.2f C" % read_celsius(fd))
    os.close(fd)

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
