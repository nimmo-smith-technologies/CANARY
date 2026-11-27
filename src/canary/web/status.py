"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

What the web interface's status page shows (issue #27), gathered without
touching anything the acquisition loop owns. While the camera lock is held, the
sensor values come from the state file the acquisition loop publishes, not from
the I2C bus. Every source is optional: one that fails shows up as None (with an
error note) and the rest of the page still works.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import battery
import bootlog
import camera_lock
import datastore
import storage
from identity import read_system_id
from sensors import I2CBus

STATE_STALE_S = 15.0  # a state file older than this, with the lock held, is flagged
BATTERY_CACHE_S = 10.0
PMIC_CACHE_S = 30.0  # the PMIC interrupt thread is looked for in /proc at most this often
SENSOR_CACHE_S = 2.0  # several open pages poll; the I2C bus is read at most this often
BOARD_CACHE_S = 10.0
THERMAL_CACHE_S = 10.0  # the docked-sampling temperature guard (thermal.py) is evaluated at most this often for the page  # the DS3231 converts its temperature every 64 s


def _existing(path):
    """The nearest parent of `path` that exists, so the disk figures work before the data directory is made."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return p


def read_uptime_s(path="/proc/uptime"):
    try:
        return float(Path(path).read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def read_state_file(path, now):
    """The acquisition loop's published state, or None; adds `age_s`."""
    try:
        state = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    updated = state.get("updated_unix")
    state["age_s"] = None if updated is None else round(now - updated, 1)
    return state


def find_iw():
    """`iw` lives in /usr/sbin, which is not on every process's PATH."""
    return shutil.which("iw", path=os.pathsep.join([os.environ.get("PATH", ""), "/usr/sbin", "/sbin"])) or "iw"


def read_wifi(runner=subprocess.run, iface="wlan0", iw=None):
    """SSID and number of joined clients from `iw`, or None."""
    iw = iw or find_iw()
    try:
        info = runner([iw, "dev", iface, "info"], capture_output=True, text=True, timeout=5).stdout
        stations = runner([iw, "dev", iface, "station", "dump"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    ssid = None
    for line in info.splitlines():
        line = line.strip()
        if line.startswith("ssid "):
            ssid = line[5:]
    if ssid is None:
        return None
    return {"ssid": ssid, "clients": sum(1 for l in stations.splitlines() if l.startswith("Station "))}


class BatteryReader:
    """Battery voltage in mV through the monitor's own ADC code, cached for a few seconds."""

    def __init__(self, conf=battery.CONF, clock=time.time):
        self.conf = conf
        self.clock = clock
        self._cache = (0.0, None, None)

    def read(self):
        now = self.clock()
        at, mv, err = self._cache
        if now - at < BATTERY_CACHE_S and (mv is not None or err is not None):
            return mv, err
        try:
            cfg = battery.load_config(self.conf, warn=lambda m: None)
            adc = battery.find_adc()
            scale = float((adc / "in_voltage_scale").read_text())
            mv, err = battery.volts_from_counts(battery.read_counts(adc), scale, cfg), None
        except Exception as exc:  # report, don't fail the page
            mv, err = None, str(exc)
        self._cache = (now, mv, err)
        return mv, err


def pmic_irq_state(proc="/proc"):
    """'ok' if the TPS65219 PMIC's interrupt thread is running; 'dead' if the PMIC has an interrupt but no thread, which is
    what is left after the kernel oops of issue #39 (the reed switch and power button are then not delivered); None if
    there is no such PMIC (or /proc cannot be read)."""
    try:
        with open(os.path.join(proc, "interrupts")) as f:
            if not any("tps65219" in line for line in f):
                return None
        for entry in os.scandir(proc):
            if entry.name.isdigit():
                try:
                    with open(os.path.join(entry.path, "comm")) as f:
                        if re.match(r"^irq/\d+-tps65219", f.read().strip()):
                            return "ok"
                except OSError:
                    continue
        return "dead"
    except OSError:
        return None


class RtcTempReader:
    """Temperature in deg C from the DS3231 RTC (bus 2, 0x68): its own die, on the underside of the PCB, so it follows the board (the PB2's
    heat) and not the air or the cell; at a cold boot it equals the room.
    One short transaction, so it is read even while the acquisition loop uses the bus; cached for a few seconds."""

    def __init__(self, bus_path=bootlog.RTC_BUS, bus_factory=I2CBus, clock=time.time):
        self.bus_path = bus_path
        self.bus_factory = bus_factory
        self.clock = clock
        self._cache = (-1e9, None, None)

    def read(self):
        """(temperature_c, error); one of them is None."""
        now = self.clock()
        at, temp, err = self._cache
        if now - at < BOARD_CACHE_S:
            return temp, err
        try:
            bus = self.bus_factory(self.bus_path)
            try:
                regs = bus.transfer(bootlog.RTC_ADDR, b"\x11", 2)
            finally:
                bus.close()
            msb = regs[0] - 256 if regs[0] > 127 else regs[0]
            temp, err = msb + (regs[1] >> 6) * 0.25, None
        except Exception as exc:  # report, don't fail the page
            temp, err = None, str(exc)
        self._cache = (now, temp, err)
        return temp, err


class StatusCollector:
    def __init__(self, sensor_reader=None, battery_reader=None, lock_path=camera_lock.LOCK_FILE,
                 state_path="/dev/shm/canary-acquisition.json", data_dir=None,
                 system_id_file=None, clock=time.time, wifi_reader=read_wifi, hostname=None, rtc_reader=None, thermal_guard=None):
        self.sensor_reader = sensor_reader
        self.thermal_guard = thermal_guard
        self._thermal_cache = (-1e9, None)
        self.rtc_reader = rtc_reader
        self.battery_reader = battery_reader or BatteryReader(clock=clock)
        self.lock_path = lock_path
        self.state_path = state_path
        self._data_dir = Path(data_dir) if data_dir else None
        self.system_id_file = system_id_file
        self.clock = clock
        self.wifi_reader = wifi_reader
        self.hostname = hostname
        self._sensor_cache = (0.0, None)
        self._pmic = (-1e9, None)

    @property
    def data_dir(self):
        """Where the disk figures are taken: the data store, resolved each time (see WebApp.data_root)."""
        return self._data_dir or _existing(datastore.default_output_root())

    @data_dir.setter
    def data_dir(self, value):
        self._data_dir = Path(value) if value else None

    def _pmic_irq(self, now):
        if now - self._pmic[0] >= PMIC_CACHE_S:
            self._pmic = (now, pmic_irq_state())
        return self._pmic[1]

    def thermal_state(self):
        """The docked-sampling temperature guard's state (thermal.py), or None without a guard; read at most every THERMAL_CACHE_S."""
        if self.thermal_guard is None:
            return None
        now = self.clock()
        at, st = self._thermal_cache
        if st is None or now - at >= THERMAL_CACHE_S:
            try:
                st = self.thermal_guard.poll_once()
            except Exception as exc:  # report, don't fail the page
                st = {"blocked": False, "applies": False, "reason": "the temperature guard failed: {}".format(exc)}
            self._thermal_cache = (now, st)
        return st

    def collect(self):
        now = self.clock()
        sid, sid_problem = (read_system_id(self.system_id_file) if self.system_id_file
                            else read_system_id())
        held = camera_lock.is_held(self.lock_path)
        state = read_state_file(self.state_path, now) if held else None
        mv, mv_err = self.battery_reader.read()
        board, board_err = self.rtc_reader.read() if self.rtc_reader is not None else (None, None)
        usage = None
        try:
            u = shutil.disk_usage(self.data_dir)
            usage = {"free_mb": u.free // 2**20, "total_mb": u.total // 2**20,
                     "free_bytes": u.free, "total_bytes": u.total}
        except OSError:
            pass

        # paused: the camera is in use by something other than an acquisition (a capture, the live preview), which
        # publishes no sensor values, so none are read here either
        sensors = {"pressure_dbar": None, "temperature_c": None, "source": None, "error": None, "paused": False}
        if state is not None and state.get("running"):
            sensors.update(pressure_dbar=state.get("pressure_dbar"), temperature_c=state.get("temperature_c"),
                           source="acquisition")
        elif not held and self.sensor_reader is not None:
            try:
                at, cached = self._sensor_cache
                if cached is None or now - at >= SENSOR_CACHE_S:
                    cached = self.sensor_reader.read()
                    self._sensor_cache = (now, cached)
                sensors.update(pressure_dbar=cached[0], temperature_c=cached[1], source="live")
            except Exception as exc:
                sensors["error"] = str(exc)
        elif held:
            sensors["paused"] = True

        # What the free space can hold. While acquiring, use the run's own figures (its reserve,
        # the real frame size, its rate); otherwise the defaults, at the default sampling rate.
        running = state is not None and bool(state.get("running"))
        capacity = None
        if running and state.get("free_bytes") is not None:
            capacity = storage.capacity(state["free_bytes"], state["reserve_bytes"], state["frame_bytes"],
                                        state.get("target_hz") or storage.DEFAULT_RATE_HZ)
        elif usage is not None:
            capacity = storage.capacity(usage["free_bytes"], storage.DEFAULT_RESERVE_BYTES,
                                        storage.FRAME_BYTES_ESTIMATE, storage.DEFAULT_RATE_HZ)
        if capacity is not None:
            capacity["running"] = running

        acquisition = {"running": False, "holder": None}
        if held:
            acquisition["holder"] = camera_lock.describe_holder(self.lock_path)
            if state is not None and state.get("running"):
                acquisition.update({k: state.get(k) for k in
                                    ("running", "frames", "rate_hz", "target_hz", "recoveries", "output_dir",
                                     "started_unix", "age_s")})
                acquisition["stale"] = state.get("age_s") is not None and state["age_s"] > STATE_STALE_S

        return {
            "time_unix": now,
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "uptime_s": read_uptime_s(),
            "pmic_irq": self._pmic_irq(now),
            "hostname": self.hostname or os.uname().nodename,
            "system_id": sid, "system_id_problem": sid_problem,
            "battery_mv": None if mv is None else round(mv), "battery_error": mv_err,
            "board_temp_c": board, "board_temp_error": board_err,
            "thermal": self.thermal_state(),
            "disk": usage,
            "capacity": capacity,
            "sensors": sensors,
            "camera_busy": held,
            "acquisition": acquisition,
            "wifi": self.wifi_reader() if self.wifi_reader else None,
        }
