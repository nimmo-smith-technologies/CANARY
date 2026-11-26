#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Boot log (issue #25): records how the board came up and what state it found, so an
unexpected reset or a power-up that did not happen can be understood afterwards. One
record per boot is printed (it lands in the journal) and appended to
/var/lib/canary/boot.log:

    === boot 2026-10-08T07:30:00Z ===
    previous_shutdown=unclean
    pmic_power_up=0x98 (src=first-supply-detect state=ACTIVE retry=0 from_off=0)
    pmic_faults=none
    ...

and at an orderly shutdown a marker line:

    --- clean shutdown 2026-10-08T09:10:00Z uptime_s=6000 battery_mV=3912

A boot record that is not followed by that marker was not shut down cleanly (power loss,
brown-out, hang, force-off).

What is recorded (every item is best effort: one that cannot be read is reported as
unreadable and never stops the others):
  - the PMIC (TPS65219, I2C bus 3, 0x30): POWER_UP_STATUS_REG (why it powered up, its
    state, and the retry count: after two failed power-up retries it stays in INITIALIZE
    until VSYS is power-cycled), the interrupt/fault flag registers 0x2B-0x33, and two
    configuration registers. Reads are plain register reads and clear nothing. The
    kernel's PMIC driver handles the PMIC interrupt during boot and may already have
    cleared fault flags by the time this runs; POWER_UP_STATUS_REG is not cleared by it.
  - the DS3231 RTC (bus 2, 0x68): the oscillator-stop flag and its temperature, which
    is the chip's own die on the PCB underside: it follows the board (the PB2's heat), and equals the room at a cold boot.
  - the battery voltage through the ADC (battery.py), the SoC thermal zones, the USB
    devices present, the free space, kernel Oops/WARNING counts and whether the
    filesystem needed a journal recovery.

    python3 bootlog.py            record this boot (what the systemd service does at start)
    python3 bootlog.py stop       record a clean shutdown (the service's ExecStop)
    python3 bootlog.py --print    show the record without writing the file
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PMIC_BUS, PMIC_ADDR = "/dev/i2c-3", 0x30
RTC_BUS, RTC_ADDR = "/dev/i2c-2", 0x68
LOG_FILE = "/var/lib/canary/boot.log"
MAX_LOG_BYTES, KEEP_LOG_BYTES = 200_000, 100_000
DATA_ROOT = "/srv/canary/data"

PMIC_STATES = {0: "transition", 1: "INITIALIZE", 2: "STANDBY", 3: "ACTIVE"}
PMIC_POWER_UP, PMIC_INT_MASK_UV, PMIC_MFP_2 = 0x35, 0x24, 0x20
# fault flag registers (TPS65219 datasheet, 7.7): offset -> (name, {bit: flag}); a bit
# not named here is shown as <register>.bitN if set
PMIC_FLAGS = {
    0x2B: ("INT_SOURCE", {7: "INT_PB", 6: "INT_LDO_3_4", 5: "INT_LDO_1_2", 4: "INT_BUCK_3",
                          3: "INT_BUCK_1_2", 2: "INT_SYSTEM", 1: "INT_RV", 0: "INT_TIMEOUT_RV_SD"}),
    0x2C: ("INT_LDO_3_4", {5: "LDO4_UV", 4: "LDO4_OC", 3: "LDO4_SCG", 2: "LDO3_UV", 1: "LDO3_OC", 0: "LDO3_SCG"}),
    0x2D: ("INT_LDO_1_2", {5: "LDO2_UV", 4: "LDO2_OC", 3: "LDO2_SCG", 2: "LDO1_UV", 1: "LDO1_OC", 0: "LDO1_SCG"}),
    0x2E: ("INT_BUCK_3", {3: "BUCK3_UV", 2: "BUCK3_NEG_OC", 1: "BUCK3_OC", 0: "BUCK3_SCG"}),
    0x2F: ("INT_BUCK_1_2", {7: "BUCK2_UV", 6: "BUCK2_NEG_OC", 5: "BUCK2_OC", 4: "BUCK2_SCG",
                            3: "BUCK1_UV", 2: "BUCK1_NEG_OC", 1: "BUCK1_OC", 0: "BUCK1_SCG"}),
    0x30: ("INT_SYSTEM", {7: "SENSOR_0_HOT", 6: "SENSOR_1_HOT", 5: "SENSOR_2_HOT", 4: "SENSOR_3_HOT",
                          3: "SENSOR_0_WARM", 2: "SENSOR_1_WARM", 1: "SENSOR_2_WARM", 0: "SENSOR_3_WARM"}),
    0x31: ("INT_RV", {6: "LDO4_RV", 5: "LDO3_RV", 4: "LDO2_RV", 3: "LDO1_RV", 2: "BUCK3_RV", 1: "BUCK2_RV", 0: "BUCK1_RV"}),
    0x32: ("INT_TIMEOUT_RV_SD", {7: "TIMEOUT", 6: "LDO4_RV_SD", 5: "LDO3_RV_SD", 4: "LDO2_RV_SD"}),
    0x33: ("INT_PB", {1: "PB_RISING_EDGE_DET", 0: "PB_FALLING_EDGE_DET"}),  # bit 2 is the live pin level
}
PMIC_FLAG_MASKS = {0x33: 0x03}  # bits that are flags, where the register also holds status


def utc_now(clock=time.time):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock()))


def unreadable(e):
    return "unreadable ({})".format(str(e) or type(e).__name__)


# --- decoding (pure functions) ----------------------------------------------------------

def decode_power_up(v):
    """POWER_UP_STATUS_REG (0x35): bit 7 first-supply-detect, 6 button/EN pin, 5 cold reset,
    4-3 state, 2-1 retry count, 0 powered up from OFF."""
    src = [name for bit, name in ((7, "first-supply-detect"), (6, "button/EN"), (5, "cold-reset")) if v >> bit & 1]
    return "src={} state={} retry={} from_off={}".format(
        ",".join(src) or "none", PMIC_STATES[(v >> 3) & 3], (v >> 1) & 3, v & 1)


def decode_flags(regs):
    """Names of the fault flags set in {offset: value}, in register order."""
    out = []
    for offset in sorted(PMIC_FLAGS):
        if offset not in regs:
            continue
        name, bits = PMIC_FLAGS[offset]
        value = regs[offset] & PMIC_FLAG_MASKS.get(offset, 0xFF)
        for bit in range(7, -1, -1):
            if value >> bit & 1:
                out.append(bits.get(bit, "{}.bit{}".format(name, bit)))
    return out


def decode_rtc(r):
    """(oscillator stopped, temperature in C) from the DS3231 registers 0x00-0x12.
    The temperature is registers 0x11 (signed whole degrees) and 0x12 (top two bits, quarters)."""
    msb = r[0x11] - 256 if r[0x11] > 127 else r[0x11]
    return bool(r[0x0F] & 0x80), msb + (r[0x12] >> 6) * 0.25


def previous_shutdown(text):
    """'none' for an empty log, 'clean' if the last record ends with a shutdown marker, else 'unclean'."""
    marks = [ln for ln in text.splitlines() if ln.startswith(("=== boot", "--- clean shutdown"))]
    if not marks:
        return "none"
    return "clean" if marks[-1].startswith("--- clean") else "unclean"


def trim_log(text, max_bytes=MAX_LOG_BYTES, keep_bytes=KEEP_LOG_BYTES):
    """Drops the oldest records when the log is over max_bytes, keeping about keep_bytes."""
    if len(text.encode()) <= max_bytes:
        return text
    tail = text[-keep_bytes:]
    at = tail.find("=== boot")
    return tail[at:] if at >= 0 else tail


# --- collectors: each returns a list of "key=value" lines ------------------------------------

def pmic_lines(bus_factory):
    try:
        bus = bus_factory(PMIC_BUS)
    except OSError as e:
        return ["pmic={}".format(unreadable(e))]
    try:
        read = lambda reg: bus.transfer(PMIC_ADDR, bytes([reg]), 1)[0]
        up = read(PMIC_POWER_UP)
        regs = {offset: read(offset) for offset in PMIC_FLAGS}
        cfg = (read(PMIC_MFP_2), read(PMIC_INT_MASK_UV))
    except OSError as e:
        return ["pmic={}".format(unreadable(e))]
    finally:
        bus.close()
    flags = decode_flags(regs)
    return ["pmic_power_up=0x{:02x} ({})".format(up, decode_power_up(up)),
            "pmic_faults={}".format(",".join(flags) or "none"),
            "pmic_flag_registers={}".format(" ".join("{:02X}:{:02x}".format(o, regs[o]) for o in sorted(regs))),
            "pmic_config=MFP_2_CONFIG:0x{:02x} INT_MASK_UV:0x{:02x}".format(*cfg)]


def rtc_lines(bus_factory):
    try:
        bus = bus_factory(RTC_BUS)
    except OSError as e:
        return ["rtc={}".format(unreadable(e))]
    try:
        stopped, temp = decode_rtc(bus.transfer(RTC_ADDR, b"\x00", 19))
    except OSError as e:
        return ["rtc={}".format(unreadable(e))]
    finally:
        bus.close()
    return ["rtc_oscillator_stopped={}".format(int(stopped)), "rtc_temp_c={:.2f}".format(temp)]


def battery_lines():
    try:
        import battery
        cfg = battery.load_config(warn=lambda m: None)
        adc = battery.find_adc()
        scale = float((adc / "in_voltage_scale").read_text())
        return ["battery_mV={:.0f}".format(battery.volts_from_counts(battery.read_counts(adc), scale, cfg))]
    except Exception as e:
        return ["battery_mV={}".format(unreadable(e))]


def thermal_lines(root="/sys/class/thermal"):
    try:
        zones = []
        for z in sorted(glob.glob(os.path.join(root, "thermal_zone*"))):
            name = Path(z, "type").read_text().strip()
            zones.append("{}:{:.1f}".format(name, int(Path(z, "temp").read_text()) / 1000))
        return ["soc_temp_c={}".format(",".join(zones) or "none")]
    except (OSError, ValueError) as e:
        return ["soc_temp_c={}".format(unreadable(e))]


def usb_lines(root="/sys/bus/usb/devices"):
    try:
        found = []
        for d in sorted(glob.glob(os.path.join(root, "*"))):
            p = Path(d)
            if not (p / "idVendor").exists() or (p / "bDeviceClass").read_text().strip() == "09":  # not hubs
                continue
            try:
                product = (p / "product").read_text().strip()
            except OSError:
                product = "?"
            found.append("{}:{}({})".format((p / "idVendor").read_text().strip(),
                                            (p / "idProduct").read_text().strip(), product))
        return ["usb_devices={}".format(",".join(found) or "none")]
    except OSError as e:
        return ["usb_devices={}".format(unreadable(e))]


def disk_lines():
    out = []
    for key, path in (("free_root_mb", "/"), ("free_data_mb", DATA_ROOT)):
        try:
            out.append("{}={:.0f}".format(key, shutil.disk_usage(path).free / 2 ** 20))
        except OSError:
            if key == "free_root_mb":
                out.append("{}=unreadable".format(key))
    return out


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


def pmic_irq_lines():
    return ["pmic_irq_thread={}".format(pmic_irq_state() or "NA")]


def kernel_lines(run=subprocess.run):
    """Counts of kernel Oops/BUG/WARNING lines and ext4 journal recoveries in this boot's kernel log."""
    text = None
    for cmd in (["dmesg"], ["journalctl", "-k", "-b", "--no-pager", "-q"]):
        try:
            r = run(cmd, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and r.stdout.strip():
            text = r.stdout
            break
    if text is None:
        return ["kernel_log=unreadable"]
    trouble = len(re.findall(r"Oops:|BUG:|WARNING:|Call trace", text))
    recovered = len(re.findall(r"EXT4-fs .*(recovery complete|orphan cleanup)", text))
    return ["kernel_trouble_lines={}".format(trouble), "ext4_journal_recoveries={}".format(recovered)]


def identity_lines():
    try:
        from identity import read_system_id
        sid, why = read_system_id()
        return ["system_id={}".format(sid or "NA ({})".format(why))]
    except Exception as e:
        return ["system_id={}".format(unreadable(e))]


def uptime_s():
    return float(Path("/proc/uptime").read_text().split()[0])


def build_record(previous, bus_factory=None, clock=time.time):
    if bus_factory is None:
        from sensors import I2CBus as bus_factory
    lines = ["=== boot {} ===".format(utc_now(clock)), "previous_shutdown={}".format(previous)]
    try:
        lines.append("kernel={}".format(os.uname().release))
        lines.append("boot_id={}".format(Path("/proc/sys/kernel/random/boot_id").read_text().strip()))
        lines.append("uptime_s={:.0f}".format(uptime_s()))
    except OSError:
        pass
    for collect in (identity_lines, lambda: pmic_lines(bus_factory), lambda: rtc_lines(bus_factory),
                    battery_lines, thermal_lines, usb_lines, disk_lines, pmic_irq_lines, kernel_lines):
        try:
            lines.extend(collect())
        except Exception as e:  # never let one item stop the record
            lines.append("error={}".format(unreadable(e)))
    return lines


def append(path, text):
    """Appends to the log, trimming it when it has grown large. Returns False if it cannot be written."""
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        old = p.read_text() if p.exists() else ""
        p.write_text(trim_log(old + text))
        return True
    except OSError as e:
        print("cannot write {}: {}".format(path, e), file=sys.stderr)
        return False


def read_log(path):
    try:
        return Path(path).read_text()
    except OSError:
        return ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=("start", "stop"), default="start")
    ap.add_argument("--file", default=LOG_FILE)
    ap.add_argument("--print", action="store_true", help="show the record without writing the log file")
    args = ap.parse_args(argv)

    if args.action == "stop":
        battery = next((ln for ln in battery_lines() if ln.startswith("battery_mV=")), "battery_mV=unreadable")
        line = "--- clean shutdown {} uptime_s={:.0f} {}\n".format(utc_now(), uptime_s(), battery)
        print(line.rstrip())
        if not args.print:
            append(args.file, line)
        return 0

    lines = build_record(previous_shutdown(read_log(args.file)))
    print("\n".join(lines))
    if not args.print:
        append(args.file, "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
