#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Calibrates the battery-voltage ADC reading against a multimeter (issue #25):
fits GAIN and OFFSET_MV so that

    true voltage = GAIN * (counts * scale * DIVIDER) + OFFSET_MV

Method: put several known voltages on the divider's top end (the VBAT node,
normally the battery; a bench supply set to, say, 3.0, 3.3, 3.6, 3.9 and 4.2 V
works with the battery disconnected from the divider), measure each with a
multimeter at the divider, and enter the reading when asked. The tool reads
the ADC itself while the voltage is held steady. Two points are the minimum;
five spread over the range give a useful check on the fit.

    python3 calibrate_battery_adc.py              # prompts for each point, prints the result
    sudo python3 calibrate_battery_adc.py --write # also writes GAIN/OFFSET_MV to /etc/canary/battery.conf
"""
import argparse
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import battery  # noqa: E402


def fit_line(points):
    """Least-squares fit true = gain * nominal + offset to [(nominal_mv, true_mv), ...]."""
    if len(points) < 2:
        raise ValueError("at least two points are needed")
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    if max(xs) - min(xs) < 300:
        raise ValueError("the points must span at least 300 mV")
    mx, my = statistics.mean(xs), statistics.mean(ys)
    gain = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x in xs)
    offset = my - gain * mx
    residuals = [y - (gain * x + offset) for x, y in points]
    return gain, offset, residuals


def update_config(path, gain, offset):
    """Set GAIN and OFFSET_MV in the config file, keeping every other line."""
    try:
        lines = open(path).read().splitlines()
    except FileNotFoundError:
        lines = []
    new = {"GAIN": "%.5f" % gain, "OFFSET_MV": "%.1f" % offset}
    out, seen = [], set()
    for line in lines:
        key = line.partition("=")[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and key in new:
            out.append("%s=%s" % (key, new[key]))
            seen.add(key)
        else:
            out.append(line)
    for key, val in new.items():
        if key not in seen:
            out.append("%s=%s" % (key, val))
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help="write the result to the config file (needs root)")
    ap.add_argument("--config", default=battery.CONF)
    args = ap.parse_args()

    nominal_cfg = dict(battery.DEFAULTS, GAIN=1.0, OFFSET_MV=0.0)
    adc = battery.find_adc()
    scale = float((adc / "in_voltage_scale").read_text())
    points = []
    print("Hold the divider input steady at a known voltage, measure it with the multimeter,\n"
          "and enter the reading in volts. Press Enter with nothing typed to finish.\n")
    while True:
        text = input("point %d: multimeter reading in volts (Enter to finish): " % (len(points) + 1)).strip()
        if not text:
            break
        try:
            true_mv = float(text) * 1000.0
        except ValueError:
            print("  not a number; try again")
            continue
        print("  reading the ADC for about 3 s ...")
        counts = []
        for _ in range(150):
            counts.append(battery.read_counts(adc, samples=1))
            time.sleep(0.02)
        mean = statistics.mean(counts)
        nominal = battery.volts_from_counts(mean, scale, nominal_cfg)
        print("  ADC %.1f counts (sd %.1f) -> %.0f mV nominal; multimeter %.0f mV; difference %+.0f mV" % (
            mean, statistics.stdev(counts), nominal, true_mv, nominal - true_mv))
        points.append((nominal, true_mv))

    if len(points) < 2:
        sys.exit("need at least two points; nothing written")
    try:
        gain, offset, residuals = fit_line(points)
    except ValueError as exc:
        sys.exit("cannot fit: %s" % exc)
    print("\nFit over %d points:" % len(points))
    for (nom, true), r in zip(points, residuals):
        print("  nominal %5.0f mV  multimeter %5.0f mV  residual %+.1f mV" % (nom, true, r))
    print("\nGAIN=%.5f\nOFFSET_MV=%.1f" % (gain, offset))
    if not 0.9 <= gain <= 1.1:
        print("WARNING: the gain is more than 10%% from 1; check the divider resistors and the readings")
    if args.write:
        update_config(args.config, gain, offset)
        print("written to %s" % args.config)
    else:
        print("\n(not written; run with --write as root to save it)")


if __name__ == "__main__":
    main()
