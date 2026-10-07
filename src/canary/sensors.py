#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Pressure and temperature sensors on the shared I2C bus (issue #30): the Blue
Robotics Bar30 (MS5837-30BA, address 0x76) and Celsius (TSYS01, address 0x77).
Pure Python on the Linux I2C character device; no extra packages and no root
(the user must be in the `i2c` group).

Pressure is absolute, in dbar (1 dbar = 100 mbar), so it includes the
atmosphere (about 10.1 dbar in air at sea level); depth is derived
downstream. Temperature is from the Celsius sensor (the Bar30's own
temperature is far less accurate and is used only to compensate its pressure).

SensorSampler reads both sensors in a background thread, so the I2C
conversions never delay frame capture, and hands the latest reading to the
acquisition loop. Sensors that are missing or fail read as NA; they never stop
an acquisition.
"""
import ctypes
import errno
import fcntl
import os
import threading
import time

I2C_RDWR = 0x0707
I2C_M_RD = 0x0001

BAR30_ADDR = 0x76
CELSIUS_ADDR = 0x77
MBAR_PER_DBAR = 100.0


class I2cMsg(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16),
                ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_uint8))]


class I2cRdwrData(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(I2cMsg)), ("nmsgs", ctypes.c_uint32)]


class I2CBus:
    """One I2C bus (/dev/i2c-N): combined write-then-read transactions."""

    def __init__(self, path="/dev/i2c-2"):
        self.path = path
        self._fd = os.open(path, os.O_RDWR)

    def close(self):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def transfer(self, addr, write=b"", read=0):
        """Write, then read (repeated start). Returns the bytes read. Raises OSError on
        failure (errno 121, EREMOTEIO, means nothing acknowledged the address)."""
        msgs, keep, rbuf = [], [], None
        if write:
            wbuf = (ctypes.c_uint8 * len(write))(*write)
            keep.append(wbuf)
            msgs.append(I2cMsg(addr, 0, len(write), ctypes.cast(wbuf, ctypes.POINTER(ctypes.c_uint8))))
        if read:
            rbuf = (ctypes.c_uint8 * read)()
            keep.append(rbuf)
            msgs.append(I2cMsg(addr, I2C_M_RD, read, ctypes.cast(rbuf, ctypes.POINTER(ctypes.c_uint8))))
        arr = (I2cMsg * len(msgs))(*msgs)
        fcntl.ioctl(self._fd, I2C_RDWR, I2cRdwrData(arr, len(msgs)))
        return bytes(rbuf) if rbuf else b""


def describe_error(e):
    if isinstance(e, OSError) and e.errno == errno.EREMOTEIO:
        return "no response (nothing acknowledged the address)"
    return str(e)


# --- conversions (pure functions) -------------------------------------------------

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


def ms5837_30ba(c, d1, d2):
    """Pressure (mbar) and temperature (deg C) from the PROM words c[0..6] and the raw
    pressure/temperature conversions d1, d2, with second-order compensation."""
    c1, c2, c3, c4, c5, c6 = c[1:7]
    dt = d2 - c5 * 256
    temp = 2000 + dt * c6 // 8388608
    off = c2 * 65536 + c4 * dt // 128
    sens = c1 * 32768 + c3 * dt // 256
    if temp < 2000:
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
    p = ((d1 * (sens - sensi) // 2097152 - (off - offi)) // 8192) / 10.0
    return p, (temp - ti) / 100.0


def tsys01_temperature(prom, adc24):
    """Temperature (deg C) from the 8 PROM words (0xA0..0xAE as integers) and the 24-bit
    conversion."""
    k0, k1, k2, k3, k4 = prom[5], prom[4], prom[3], prom[2], prom[1]
    a = adc24 / 256.0
    return (-2 * k4 * 1e-21 * a ** 4 + 4 * k3 * 1e-16 * a ** 3 - 2 * k2 * 1e-11 * a ** 2
            + k1 * 1e-6 * a - 1.5 * k0 * 1e-2)


# --- the sensors ------------------------------------------------------------------

class Bar30:
    def __init__(self, bus, addr=BAR30_ADDR):
        self.bus, self.addr, self.c = bus, addr, None

    def init(self):
        self.bus.transfer(self.addr, b"\x1e")  # reset
        time.sleep(0.02)
        c = [int.from_bytes(self.bus.transfer(self.addr, bytes([r]), 2), "big")
             for r in range(0xA0, 0xAE, 2)]
        if crc4_ms5837(c) != c[0] >> 12:
            raise ValueError("Bar30 calibration PROM checksum failed (flaky connection?)")
        self.c = c

    def _adc(self, cmd):
        self.bus.transfer(self.addr, bytes([cmd]))
        time.sleep(0.025)
        return int.from_bytes(self.bus.transfer(self.addr, b"\x00", 3), "big")

    def read(self):
        """(pressure_mbar, temperature_c)"""
        if self.c is None:
            self.init()
        return ms5837_30ba(self.c, self._adc(0x4A), self._adc(0x5A))


class Celsius:
    def __init__(self, bus, addr=CELSIUS_ADDR):
        self.bus, self.addr, self.prom = bus, addr, None

    def init(self):
        self.bus.transfer(self.addr, b"\x1e")  # reset
        time.sleep(0.02)
        words = [self.bus.transfer(self.addr, bytes([r]), 2) for r in range(0xA0, 0xB0, 2)]
        if sum(b for w in words for b in w) % 256:
            raise ValueError("Celsius calibration PROM checksum failed (flaky connection?)")
        self.prom = [int.from_bytes(w, "big") for w in words]

    def read(self):
        """temperature_c"""
        if self.prom is None:
            self.init()
        self.bus.transfer(self.addr, b"\x48")
        time.sleep(0.015)
        return tsys01_temperature(self.prom, int.from_bytes(self.bus.transfer(self.addr, b"\x00", 3), "big"))


# --- background sampling -------------------------------------------------------

class SensorSampler:
    """Reads the sensors in a background thread; `snapshot()` returns the latest values.

    A failed read leaves that sensor's value out (NA) and, after `retry_after` seconds,
    the sensor is initialised again (a loose connection can recover)."""

    def __init__(self, bar30, celsius, interval=0.2, max_age=2.0, clock=time.time, on_event=None,
                 retry_after=5.0):
        self.bar30, self.celsius = bar30, celsius
        self.interval, self.max_age, self.clock = interval, max_age, clock
        self.on_event = on_event or (lambda text: None)
        self.retry_after = retry_after
        self._lock = threading.Lock()
        self._p_dbar = self._t_c = None
        self._p_ts = self._t_ts = None
        self._ok = {"bar30": None, "celsius": None}
        self._failed_at = {"bar30": None, "celsius": None}
        self._stop = threading.Event()
        self._thread = None

    def _note(self, name, ok, detail=""):
        if self._ok[name] != ok:
            self._ok[name] = ok
            self.on_event("sensor {} {}{}".format(name, "ok" if ok else "unavailable",
                                                  ": " + detail if detail else ""))

    def poll_once(self):
        now = self.clock()
        for name, sensor in (("bar30", self.bar30), ("celsius", self.celsius)):
            if sensor is None:
                continue
            failed_at = self._failed_at[name]
            if failed_at is not None and now - failed_at < self.retry_after:
                continue
            try:
                if failed_at is not None:
                    sensor.init()
                value = sensor.read()
            except Exception as exc:  # any failure leaves the value NA
                self._failed_at[name] = now
                self._note(name, False, describe_error(exc))
                with self._lock:
                    if name == "bar30":
                        self._p_dbar = self._p_ts = None
                    else:
                        self._t_c = self._t_ts = None
                continue
            self._failed_at[name] = None
            self._note(name, True)
            with self._lock:
                if name == "bar30":
                    self._p_dbar, self._p_ts = value[0] / MBAR_PER_DBAR, now
                else:
                    self._t_c, self._t_ts = value, now

    def snapshot(self, now=None):
        """(pressure_dbar or None, temperature_c or None, age_s or None). Values older than
        max_age are dropped; age_s is that of the older of the values returned."""
        now = self.clock() if now is None else now
        with self._lock:
            p = self._p_dbar if self._p_ts is not None and now - self._p_ts <= self.max_age else None
            t = self._t_c if self._t_ts is not None and now - self._t_ts <= self.max_age else None
            stamps = [s for s, v in ((self._p_ts, p), (self._t_ts, t)) if v is not None]
        age = max(now - s for s in stamps) if stamps else None
        return p, t, age

    def _loop(self):
        while not self._stop.is_set():
            t0 = time.time()
            self.poll_once()
            self._stop.wait(max(0.0, self.interval - (time.time() - t0)))

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="sensors", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


def make_sampler(bus_path="/dev/i2c-2", interval=0.2, on_event=None):
    """Sampler on the real bus. Raises OSError if the bus cannot be opened."""
    bus = I2CBus(bus_path)
    return SensorSampler(Bar30(bus), Celsius(bus), interval=interval, on_event=on_event), bus


def format_fields(p_dbar, t_c, age_s):
    """The sensor part of the frame metadata trailer."""
    return "pressure_dbar={};temperature_c={};sensor_age_s={}".format(
        "NA" if p_dbar is None else "%.3f" % p_dbar,
        "NA" if t_c is None else "%.3f" % t_c,
        "NA" if age_s is None else "%.2f" % age_s)
