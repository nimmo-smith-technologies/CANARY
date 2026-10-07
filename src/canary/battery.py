#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Low-battery monitor (issue #25). Reads the battery voltage through the 1:2
divider on P1.19 (AIN0 of the board's AD7291-compatible ADC), logs it, and
powers the board off cleanly when it stays below a threshold, before the
battery's own protection or the board's power-path undervoltage cutoff
(about 2.9 V) can cut power mid-write. Runs as the `canary` user; powering
off needs the polkit rule installed by src/power/install.sh.

Settings are in /etc/canary/battery.conf, one KEY=value per line (read line
by line, never evaluated as shell):
    GAIN, OFFSET_MV   calibration: volts = GAIN * nominal + OFFSET_MV
                      (see tools/calibrate_battery_adc.py)
    DIVIDER           nominal divider ratio, default 2.0 (100k + 100k)
    SHUTDOWN_MV       power off below this loaded voltage, default 3300
    WARN_MV           log a warning below this, default 3500
    DEBOUNCE_S        how long the voltage must stay below SHUTDOWN_MV, default 30
    INTERVAL_S        seconds between readings, default 10
An invalid value is replaced by its default (logged).

    python3 battery.py                run the monitor
    python3 battery.py --once         print the battery voltage and exit
    python3 battery.py --dry-run      run, but log instead of powering off

A reading below 2.5 V cannot be a battery in use (the board's power switch cuts
out at 2.9 V), so it is reported as a sense-line fault and never causes a
shutdown; a disconnected divider reads about 0 mV.
"""
import argparse
import glob
import subprocess
import sys
import time
from pathlib import Path

CONF = "/etc/canary/battery.conf"
ADC_NAME = "ad7291"
CHANNEL = 0
SAMPLES = 16
SAMPLE_GAP_S = 0.02
HYSTERESIS_MV = 100
MIN_PLAUSIBLE_MV = 2500  # below this the sense line is faulty: the board's power switch cuts out at 2.9 V
INFO_EVERY_S = 600

DEFAULTS = {"GAIN": 1.0, "OFFSET_MV": 0.0, "DIVIDER": 2.0, "SHUTDOWN_MV": 3300.0,
            "WARN_MV": 3500.0, "DEBOUNCE_S": 30.0, "INTERVAL_S": 10.0}
LIMITS = {"GAIN": (0.5, 2.0), "OFFSET_MV": (-500.0, 500.0), "DIVIDER": (1.0, 10.0),
          "SHUTDOWN_MV": (2800.0, 4000.0), "WARN_MV": (2800.0, 4200.0),
          "DEBOUNCE_S": (1.0, 600.0), "INTERVAL_S": (1.0, 600.0)}


def log(msg):
    print(msg, flush=True)


def load_config(path=CONF, warn=log):
    """Settings from the config file; missing or invalid values fall back to the defaults."""
    cfg = dict(DEFAULTS)
    values = {}
    try:
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, val = line.partition("=")
                values[key.strip()] = val.strip()
    except FileNotFoundError:
        pass
    for key, default in DEFAULTS.items():
        if key not in values:
            continue
        try:
            v = float(values[key])
            lo, hi = LIMITS[key]
            if not lo <= v <= hi:
                raise ValueError("outside {}..{}".format(lo, hi))
            cfg[key] = v
        except ValueError as exc:
            warn("battery: invalid {}={!r} in {} ({}); using {}".format(key, values[key], path, exc, default))
    if cfg["WARN_MV"] <= cfg["SHUTDOWN_MV"]:
        warn("battery: WARN_MV must be above SHUTDOWN_MV; using the defaults for both")
        cfg["WARN_MV"], cfg["SHUTDOWN_MV"] = DEFAULTS["WARN_MV"], DEFAULTS["SHUTDOWN_MV"]
    return cfg


def find_adc():
    for d in glob.glob("/sys/bus/iio/devices/iio:device*"):
        try:
            if (Path(d) / "name").read_text().strip() == ADC_NAME:
                return Path(d)
        except OSError:
            continue
    raise FileNotFoundError("ADC {} not found".format(ADC_NAME))


def volts_from_counts(counts, scale_mv, cfg):
    """Battery voltage in mV from the average raw ADC count."""
    return (counts * scale_mv * cfg["DIVIDER"]) * cfg["GAIN"] + cfg["OFFSET_MV"]


def read_counts(adc_dir, samples=SAMPLES, gap=SAMPLE_GAP_S, sleep=time.sleep):
    """Average raw count over `samples` reads (the ADC is noisy without a filter capacitor)."""
    total = 0
    for i in range(samples):
        total += int((adc_dir / "in_voltage{}_raw".format(CHANNEL)).read_text())
        if i + 1 < samples:
            sleep(gap)
    return total / samples


class Monitor:
    """Decides what a stream of battery readings means: nothing, a warning, or a shutdown."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.low_since = None
        self.warned = False
        self.shutdown_sent = False
        self.fault = False

    def update(self, now, mv):
        """Returns None, 'warn', 'recovered', 'shutdown', 'fault' or 'fault-cleared'."""
        c = self.cfg
        if mv < MIN_PLAUSIBLE_MV:
            self.low_since = None
            if not self.fault:
                self.fault = True
                return "fault"
            return None
        if self.fault:
            self.fault = False
            return "fault-cleared"
        if mv < c["SHUTDOWN_MV"]:
            if self.low_since is None:
                self.low_since = now
            if now - self.low_since >= c["DEBOUNCE_S"] and not self.shutdown_sent:
                self.shutdown_sent = True
                return "shutdown"
        else:
            self.low_since = None
        if mv < c["WARN_MV"] and not self.warned:
            self.warned = True
            return "warn"
        if mv > c["WARN_MV"] + HYSTERESIS_MV and self.warned and not self.shutdown_sent:
            self.warned = False
            return "recovered"
        return None


def power_off():
    subprocess.run(["systemctl", "poweroff"], check=True, timeout=60)


def run(cfg, adc_dir, dry_run=False, clock=time.time, sleep=time.sleep, poweroff=power_off,
        reader=None, out=log, max_loops=None):
    scale = float((adc_dir / "in_voltage_scale").read_text())
    reader = reader or (lambda: read_counts(adc_dir))
    mon = Monitor(cfg)
    out("battery: monitoring; shutdown below {:.0f} mV for {:.0f} s, warning below {:.0f} mV".format(
        cfg["SHUTDOWN_MV"], cfg["DEBOUNCE_S"], cfg["WARN_MV"]))
    next_info = 0.0
    loops = 0
    while max_loops is None or loops < max_loops:
        loops += 1
        now = clock()
        try:
            mv = volts_from_counts(reader(), scale, cfg)
        except Exception as exc:
            out("battery: reading failed: {!r}".format(exc))
            sleep(cfg["INTERVAL_S"])
            continue
        action = mon.update(now, mv)
        if action == "fault" or (mon.fault and now >= next_info):
            out("battery: reading {:.0f} mV is below {} mV: sense line fault? no shutdown from this reading".format(
                mv, MIN_PLAUSIBLE_MV))
        elif action == "fault-cleared":
            out("battery: reading plausible again ({:.0f} mV)".format(mv))
        elif action == "warn":
            out("battery: LOW, {:.0f} mV".format(mv))
        elif action == "recovered":
            out("battery: back above {:.0f} mV ({:.0f} mV)".format(cfg["WARN_MV"] + HYSTERESIS_MV, mv))
        elif action == "shutdown":
            out("battery: {:.0f} mV, below {:.0f} mV for {:.0f} s; {}".format(
                mv, cfg["SHUTDOWN_MV"], cfg["DEBOUNCE_S"], "dry run, not powering off" if dry_run else "powering off"))
            if not dry_run:
                try:
                    poweroff()
                except Exception as exc:
                    out("battery: power-off failed: {!r}".format(exc))
                    mon.shutdown_sent = False  # try again at the next reading
        if now >= next_info:
            if not mon.fault:
                out("battery: {:.0f} mV".format(mv))
            next_info = now + INFO_EVERY_S
        sleep(cfg["INTERVAL_S"])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=CONF)
    ap.add_argument("--once", action="store_true", help="print the battery voltage and exit")
    ap.add_argument("--dry-run", action="store_true", help="log instead of powering off")
    args = ap.parse_args()
    cfg = load_config(args.config)
    adc = find_adc()
    if args.once:
        scale = float((adc / "in_voltage_scale").read_text())
        counts = read_counts(adc)
        print("{:.1f} counts -> {:.0f} mV (gain {}, offset {} mV)".format(
            counts, volts_from_counts(counts, scale, cfg), cfg["GAIN"], cfg["OFFSET_MV"]))
        return 0
    return run(cfg, adc, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
