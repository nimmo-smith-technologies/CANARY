#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Docked-sampling temperature guard: keeps the cell from charging while it is hot.

The cell (PKCELL LP803860) may be charged only between 0 and 45 C. The instrument can be reached over WiFi only
when it is on the dock (the dongle's port is powered from the dock's 5 V), and then the PB2's charger charges the cell
whenever it needs to; the firmware cannot switch the charger off and has no cell temperature. So the guard uses
what it can read:

    docked      the dock-sense input (P2.35, ADC channel 5) reads about 1300 counts docked and near zero undocked
    cell state  the battery voltage, as a mean over MEAN_S: 4.15 V and above the cell is nearly full, so the charger
                can at worst be tapering (measured 2026-11-26: a full cell sits at 4.21 to 4.24 V on the dock; a
                loaded cell in the dock's low state sagged to 4.15 V while discharging), so the limit is dropped
    temperature the DS3231 RTC (bus 2, 0x68), which sits about 0.5 mm above the cell and follows the board

The rule: while docked and the cell is below APPLY_BELOW_MV (it applies again until RELEASE_ABOVE_MV is passed:
a hysteresis, the ADC being good to about 1 %), sampling does not start when the board is at STOP_C or above, and a
running sample stops cleanly at STOP_C. It may start again once the board is below RESUME_C. Undocked, or with a
full cell, nothing is limited here. A reading that cannot be taken errs to the safe side for the battery and the dock
(treated as docked, and the limit applies) but not for the temperature (not limited, shown as unreadable). Settings
are in /etc/canary/thermal.conf, one KEY=value per line, and the first four can also be set on the Config page (saved in
/var/lib/canary/settings.json, key "thermal"; they override the file and apply at the next poll):

    STOP_C 44          the board temperature at which sampling stops (docked, cell not full)
    RESUME_C 41        below this it may start again
    APPLY_BELOW_MV 4150, RELEASE_ABOVE_MV 4170    the battery voltage, with its hysteresis
    DOCK_MIN_COUNTS 500    the dock-sense reading above which the instrument is docked
    MEAN_S 60          the seconds over which the battery voltage is averaged

This module holds the decision (`decide`, pure and tested), the readers (the ADC and the RTC) and `ThermalGuard`,
which polls them, latches the state in /dev/shm/canary-thermal.json (so that the web interface knows a run was
stopped for temperature and does not start another until the board is below RESUME_C) and, started as a thread
(`start`), keeps polling every POLL_S for the acquisition loop.

    python3 thermal.py                 print the state now
"""
import json
import os
import sys
import threading
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import battery  # noqa: E402
import bootlog  # noqa: E402
from sensors import I2CBus  # noqa: E402

CONF = "/etc/canary/thermal.conf"
SETTINGS_PATH = "/var/lib/canary/settings.json"      # what the Config page saves (key "thermal"); it overrides the file above
SETTINGS_KEY = "thermal"
STATE_FILE = "/dev/shm/canary-thermal.json"
DOCK_CHANNEL = 5
POLL_S = 10.0

DEFAULTS = {"STOP_C": 44.0, "RESUME_C": 41.0, "APPLY_BELOW_MV": 4150.0, "RELEASE_ABOVE_MV": 4170.0,
            "DOCK_MIN_COUNTS": 500.0, "MEAN_S": 60.0}
PAGE_KEYS = ("STOP_C", "RESUME_C", "APPLY_BELOW_MV", "RELEASE_ABOVE_MV")      # the four the Config page sets; the other two stay in the file
LABELS = {"STOP_C": "stop temperature", "RESUME_C": "resume temperature", "APPLY_BELOW_MV": "battery voltage below which the limit applies",
          "RELEASE_ABOVE_MV": "battery voltage above which the limit is dropped"}
LIMITS = {"STOP_C": (35.0, 60.0), "RESUME_C": (30.0, 58.0), "APPLY_BELOW_MV": (3600.0, 4300.0),
          "RELEASE_ABOVE_MV": (3600.0, 4300.0), "DOCK_MIN_COUNTS": (50.0, 3000.0), "MEAN_S": (1.0, 600.0)}


def log(msg):
    print(msg, flush=True)


def _check_pairs(cfg, warn):
    if cfg["RESUME_C"] >= cfg["STOP_C"]:
        warn("thermal: RESUME_C must be below STOP_C; using the defaults for both")
        cfg["RESUME_C"], cfg["STOP_C"] = DEFAULTS["RESUME_C"], DEFAULTS["STOP_C"]
    if cfg["RELEASE_ABOVE_MV"] < cfg["APPLY_BELOW_MV"]:
        warn("thermal: RELEASE_ABOVE_MV must not be below APPLY_BELOW_MV; using the defaults for both")
        cfg["RELEASE_ABOVE_MV"], cfg["APPLY_BELOW_MV"] = DEFAULTS["RELEASE_ABOVE_MV"], DEFAULTS["APPLY_BELOW_MV"]


def _apply(cfg, values, where, warn):
    """Copy the valid settings of `values` (KEY -> number or text) into cfg; an invalid one is reported and skipped."""
    for key in DEFAULTS:
        if key not in values:
            continue
        try:
            raw = values[key]
            if isinstance(raw, bool):
                raise ValueError("not a number")
            v = float(raw)
            lo, hi = LIMITS[key]
            if not lo <= v <= hi:
                raise ValueError("outside {}..{}".format(lo, hi))
            cfg[key] = v
        except (ValueError, TypeError) as exc:
            warn("thermal: invalid {}={!r} in {} ({}); using {}".format(key, values[key], where, exc, cfg[key]))


def saved_settings(settings_path=SETTINGS_PATH):
    """What the Config page saved (KEY -> number), or {}."""
    try:
        with open(settings_path) as f:
            saved = json.load(f).get(SETTINGS_KEY, {})
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def load_config(path=CONF, warn=log, settings_path=SETTINGS_PATH):
    """Settings: the defaults, then the config file, then what the Config page saved; invalid values are skipped."""
    cfg = dict(DEFAULTS)
    values = {}
    try:
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, val = line.partition("=")
                values[key.strip()] = val.strip()
    except FileNotFoundError:
        pass
    _apply(cfg, values, path, warn)
    _check_pairs(cfg, warn)
    saved = saved_settings(settings_path)
    if saved:
        merged = dict(cfg)
        _apply(merged, saved, settings_path, warn)
        _check_pairs(merged, warn)
        cfg = merged
    return cfg


def validate_settings(values):
    """The four page settings as a clean dict of floats. ValueError (a message for the page) for anything missing or out of range."""
    out = {}
    for key in PAGE_KEYS:
        if key not in values:
            raise ValueError("{} is missing".format(LABELS[key]))
        v = values[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("{} must be a number".format(LABELS[key]))
        lo, hi = LIMITS[key]
        if not lo <= v <= hi:
            raise ValueError("{} must be between {:g} and {:g}".format(LABELS[key], lo, hi))
        out[key] = float(v)
    if out["RESUME_C"] >= out["STOP_C"]:
        raise ValueError("the resume temperature must be below the stop temperature")
    if out["RELEASE_ABOVE_MV"] < out["APPLY_BELOW_MV"]:
        raise ValueError("the voltage at which the limit is dropped must not be below the voltage at which it applies")
    return out


def save_settings(values, settings_path=SETTINGS_PATH):
    """Validate and save (the other settings in the file are kept); returns what was saved."""
    clean = validate_settings(values)
    try:
        with open(settings_path) as f:
            settings = json.load(f)
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    settings[SETTINGS_KEY] = clean
    tmp = settings_path + ".new"
    with open(tmp, "w") as f:
        json.dump(settings, f)
    os.replace(tmp, settings_path)
    return clean


def decide(board_c, mv, docked, prev_applies, prev_blocked, cfg):
    """(applies, blocked, reason) for the readings: the temperature in C, the mean battery voltage in mV, whether it is docked
    (None = unknown) and the previous result. None for a reading that is not available."""
    if docked is False:
        return False, False, "not docked: no temperature limit on sampling"
    if mv is None:
        applies = True                                                  # unknown cell state: the limit stays on
    elif prev_applies:
        applies = mv < cfg["RELEASE_ABOVE_MV"]
    else:
        applies = mv < cfg["APPLY_BELOW_MV"]
    if not applies:
        return False, False, "the cell is full ({:.0f} mV): no temperature limit on sampling".format(mv)
    if board_c is None:
        return True, False, "the board temperature cannot be read: sampling is not limited"
    stop, resume = cfg["STOP_C"], cfg["RESUME_C"]
    cell = "the cell state is unknown" if mv is None else "the cell is below {:.2f} V ({:.0f} mV)".format(cfg["APPLY_BELOW_MV"] / 1000.0, mv)
    if prev_blocked:
        if board_c >= resume:
            return True, True, "board {:.1f} C: not sampling while docked and {} until it is below {:.0f} C".format(board_c, cell, resume)
        return True, False, "board {:.1f} C is below {:.0f} C: sampling is allowed again".format(board_c, resume)
    if board_c >= stop:
        return True, True, "board {:.1f} C is at or above {:.0f} C while docked and {}: sampling is not allowed until it is below {:.0f} C".format(
            board_c, stop, cell, resume)
    return True, False, "board {:.1f} C is below {:.0f} C: sampling is allowed".format(board_c, stop)


# ---- readers ---------------------------------------------------------------------------------------------------------------

def read_dock_counts(adc=None):
    """The dock-sense reading (raw ADC counts), or None."""
    try:
        adc = adc or battery.find_adc()
        return int((adc / "in_voltage{}_raw".format(DOCK_CHANNEL)).read_text())
    except (OSError, ValueError):
        return None


def read_battery_mv(cfg_battery=None, adc=None):
    """The battery voltage in mV as the low-battery monitor reads it (the mean of 16 reads), or None."""
    try:
        cfg = cfg_battery or battery.load_config(battery.CONF, warn=lambda m: None)
        adc = adc or battery.find_adc()
        scale = float((adc / "in_voltage_scale").read_text())
        return battery.volts_from_counts(battery.read_counts(adc), scale, cfg)
    except (OSError, ValueError):
        return None


def read_board_c(bus_factory=I2CBus, path=bootlog.RTC_BUS):
    """The DS3231's temperature in C (quarter degrees), or None."""
    try:
        bus = bus_factory(path)
        try:
            regs = bus.transfer(bootlog.RTC_ADDR, b"\x11", 2)
        finally:
            bus.close()
        return (regs[0] - 256 if regs[0] > 127 else regs[0]) + (regs[1] >> 6) * 0.25
    except Exception:
        return None


class ThermalGuard:
    """Polls the three readings, keeps the battery mean and the latch, and says whether sampling is allowed. `poll_once` reads
    and decides; `start` runs it every POLL_S in a thread (the ADC read takes 0.3 s, which the frame loop must not wait for)."""

    def __init__(self, cfg=None, read_board=read_board_c, read_mv=read_battery_mv, read_dock=read_dock_counts,
                 clock=time.time, state_file=STATE_FILE, event=None, cfg_source=None):
        self.cfg = cfg or load_config()
        # cfg_source: a callable giving the settings, read again at every poll so that a change on the Config page applies at once
        # (default when no cfg is given: the config file and the saved settings)
        self.cfg_source = cfg_source or ((lambda: load_config(warn=lambda m: None)) if cfg is None else None)
        self.read_board, self.read_mv, self.read_dock = read_board, read_mv, read_dock
        self.clock = clock
        self.state_file = state_file
        self.event = event or (lambda m: None)
        self._mv = deque()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        prev = self._load()
        self._applies = bool(prev.get("applies"))
        self._blocked = bool(prev.get("blocked"))                       # a block outlives the process that set it
        self._own_unix = 0.0                                            # the time of the last state this process wrote
        self.state = dict(prev) if prev else {"blocked": False, "applies": False, "reason": "not read yet"}

    def _load(self):
        if not self.state_file:
            return {}
        try:
            return json.loads(Path(self.state_file).read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, st):
        if not self.state_file:
            return
        try:
            tmp = "{}.{}.tmp".format(self.state_file, os.getpid())
            Path(tmp).write_text(json.dumps(st))
            os.replace(tmp, self.state_file)
        except OSError:
            pass

    def poll_once(self):
        now = self.clock()
        if self.cfg_source is not None:
            try:
                self.cfg = self.cfg_source()
            except Exception:
                pass                                                    # keep the last settings
        board, mv, counts = self.read_board(), self.read_mv(), self.read_dock()
        docked = None if counts is None else counts >= self.cfg["DOCK_MIN_COUNTS"]
        with self._lock:
            other = self._load()                                        # another process (the acquisition, the web interface) may have latched a block since
            if other.get("updated_unix", 0.0) > self._own_unix:
                self._applies, self._blocked = bool(other.get("applies")), bool(other.get("blocked"))
            if mv is not None:
                self._mv.append((now, mv))
            while self._mv and now - self._mv[0][0] > self.cfg["MEAN_S"]:
                self._mv.popleft()
            mean = sum(v for _, v in self._mv) / len(self._mv) if self._mv else None
            applies, blocked, reason = decide(board, mean, docked, self._applies, self._blocked, self.cfg)
            changed = (blocked != self._blocked) or (applies != self._applies)
            self._applies, self._blocked = applies, blocked
            st = {"blocked": blocked, "applies": applies, "reason": reason, "board_c": board,
                  "battery_mv": None if mean is None else round(mean), "dock_counts": counts, "docked": docked,
                  "stop_c": self.cfg["STOP_C"], "resume_c": self.cfg["RESUME_C"], "updated_unix": now}
            self.state = st
            self._own_unix = now
        self._save(st)
        if changed:
            self.event("thermal guard: {}".format(reason))
        return st

    def start(self):
        if self._thread is not None:
            return

        def loop():
            while not self._stop.is_set():
                try:
                    self.poll_once()
                except Exception as exc:  # never end the run because the guard failed
                    self.event("thermal guard: read failed ({!r})".format(exc))
                self._stop.wait(POLL_S)

        self._thread = threading.Thread(target=loop, daemon=True, name="thermal-guard")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None


def main():
    g = ThermalGuard(state_file=None)
    print(json.dumps(g.poll_once(), indent=1))


if __name__ == "__main__":
    main()
