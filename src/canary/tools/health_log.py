#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

A line a minute about the board's health, for long tests (soaks, discharge runs): the CPU temperature, whether the WiFi dongle is on the
USB bus and how many times it has dropped off it since boot, kernel faults since boot, the load, the free space on the data disk, and the
battery voltage and the dock-sense reading, and two temperatures for the thermal baseline of the sealed housing: the RTC's (the board, in
millidegrees) and the external Celsius sensor's (the air outside the board; NA while the camera is in use, as the sensor is not read then). One line is appended to the log (default ~/soak/health.log):

    2026-11-15T09:32:43Z cpu_mC=47922 dongle=1 faults=0 load=1.46 free_MB=16735 battery_mV=3520 dock=1100 dongle_drops=2 rtc_mC=33250 ext_mC=22380

dongle_drops counts the "USB disconnect" lines of the dongle's port in this boot's kernel log (the dongle comes back by itself within a
second, so a once-a-minute look at "dongle" alone misses it). The battery voltage is read as the low-battery monitor reads it (battery.py;
the average of 16 reads of the ADC channel, the configured divider, gain and offset); dock is the raw count of the dock-sense channel
(about 0 undocked, 1000 or more docked). A value that cannot be read is NA.

    python3 health_log.py                    # until stopped, a line a minute
    python3 health_log.py --once             # one line to the terminal, nothing written
    python3 health_log.py --interval 300 --log /tmp/health.log
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import battery  # noqa: E402
import bootlog  # noqa: E402
import camera_lock  # noqa: E402
from sensors import Celsius, I2CBus  # noqa: E402

DOCK_CHANNEL = 5
FAULT_PATTERN = "Oops|BUG:|Unable to handle|Call trace"
USB_DEVICES = "/sys/bus/usb/devices"


def read_text(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def find_usb(vid_pid, root=USB_DEVICES):
    """Port name (for example 1-1) of the USB device with this vendor:product id, or None."""
    vid, pid = vid_pid.split(":")
    try:
        for d in sorted(Path(root).iterdir()):
            if read_text(d / "idVendor") == vid and read_text(d / "idProduct") == pid:
                return d.name
    except OSError:
        pass
    return None


def kernel_count(pattern, run=subprocess.run):
    """Number of lines of this boot's kernel log that match the regular expression, or None if the journal cannot be read."""
    try:
        r = run(["journalctl", "-k", "-b", "--no-pager", "-q", "-g", pattern], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 1):                       # 1: nothing matched
        return None
    return len([line for line in r.stdout.splitlines() if line.strip()])


def read_battery(cfg, adc, scale):
    try:
        return battery.volts_from_counts(battery.read_counts(adc), scale, cfg)
    except (OSError, ValueError, TypeError):
        return None


def read_dock(adc):
    try:
        return int((adc / "in_voltage{}_raw".format(DOCK_CHANNEL)).read_text())
    except (OSError, ValueError, TypeError):
        return None


def read_rtc_mc(bus_factory=I2CBus, path=bootlog.RTC_BUS):
    """The DS3231's temperature in millidegrees (a quarter degree resolution), or None."""
    try:
        bus = bus_factory(path)
        try:
            regs = bus.transfer(bootlog.RTC_ADDR, b"\x11", 2)
        finally:
            bus.close()
        return round(((regs[0] - 256 if regs[0] > 127 else regs[0]) + (regs[1] >> 6) * 0.25) * 1000)
    except Exception:
        return None


def read_ext_mc(bus_factory=I2CBus, path=bootlog.RTC_BUS, lock_path=camera_lock.LOCK_FILE):
    """The external Celsius sensor's temperature in millidegrees, or None (also while the camera is in use: the sensor is reset to be read)."""
    try:
        if camera_lock.is_held(lock_path):
            return None
        bus = bus_factory(path)
        try:
            sensor = Celsius(bus)
            sensor.init()
            return round(sensor.read() * 1000)
        finally:
            bus.close()
    except Exception:
        return None


def na(value, fmt="{}"):
    return "NA" if value is None else fmt.format(value)


def format_line(utc, cpu_mc, dongle, faults, load, free_mb, battery_mv, dock, drops, rtc_mc=None, ext_mc=None):
    return ("{} cpu_mC={} dongle={} faults={} load={} free_MB={} battery_mV={} dock={} dongle_drops={} rtc_mC={} ext_mC={}").format(
        utc, na(cpu_mc), na(dongle), na(faults), na(load), na(free_mb), na(battery_mv, "{:.0f}"), na(dock), na(drops), na(rtc_mc), na(ext_mc))


def sample(args, adc_info, now=None):
    cfg, adc, scale = adc_info if adc_info else (None, None, None)
    port = find_usb(args.dongle)
    cpu = read_text("/sys/class/thermal/thermal_zone0/temp")
    load = read_text("/proc/loadavg")
    drops = kernel_count(r"usb {}: USB disconnect".format(port or args.dongle_port)) if (port or args.dongle_port) else None
    return format_line(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
                       int(cpu) if cpu and cpu.isdigit() else None,
                       1 if port else 0,
                       kernel_count(FAULT_PATTERN),
                       load.split()[0] if load else None,
                       int(shutil.disk_usage(args.disk).free // 2**20),
                       read_battery(cfg, adc, scale) if adc else None,
                       read_dock(adc) if adc else None,
                       drops, read_rtc_mc(), read_ext_mc())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--log", default=os.path.expanduser("~/soak/health.log"), help="file the lines are appended to (default ~/soak/health.log)")
    p.add_argument("--interval", type=float, default=60.0, help="seconds between lines (default 60)")
    p.add_argument("--once", action="store_true", help="print one line and stop (nothing is written to the log)")
    p.add_argument("--dongle", default="0bda:8179", help="vendor:product id of the WiFi dongle (default 0bda:8179, the RTL8188EUS)")
    p.add_argument("--dongle-port", default="1-1", help="the dongle's USB port, used when it is off the bus (default 1-1)")
    p.add_argument("--disk", default=os.path.expanduser("~"), help="the disk whose free space is logged (default the home directory)")
    args = p.parse_args(argv)
    try:
        cfg = battery.load_config()
        adc = battery.find_adc()
        adc_info = (cfg, adc, float((adc / "in_voltage_scale").read_text()))
    except (OSError, ValueError, FileNotFoundError):
        adc_info = None                                   # no ADC (a laptop): the battery and dock are NA
    if args.once:
        print(sample(args, adc_info))
        return 0
    os.makedirs(os.path.dirname(args.log), exist_ok=True)
    while True:
        line = sample(args, adc_info)
        with open(args.log, "a") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
