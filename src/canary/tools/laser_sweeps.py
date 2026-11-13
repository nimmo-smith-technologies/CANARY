#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Characterises the laser and the camera together, using the sensor as a relative light detector. Each configuration is a short run of
the acquisition loop (acquisition.py at 1 Hz, laser on, laser offset inside the camera's exposure window); the later frames of the
run are analysed for the laser spot: the mean of a small patch at the spot centre against a patch far from it (the background), the
frame-to-frame spread of the spot patch, the spread inside the background patch (the noise per pixel), and the brightest pixel.

Three sweeps, selectable with --sweep (comma-separated, default all):

  gain     the camera gain at a short pulse: how much signal gain buys, against the rise of the black level and the noise
  width    the laser pulse width at full current: if the signal is proportional to the width the optical pulse follows the current
           pulse (a slow optical rise would make short pulses lose more than the width ratio)
  current  the laser PWM duty at a long pulse: a light-against-current curve, so the threshold and the slope

The sensor compresses bright levels (above about 150), so the high end of each curve falls off. The laser spot must be on the sensor
(see aim_helper.py for its position; set --spot to it) and the setup should be in a light-tight box: room-light changes distort the
comparison. Run on the board as the canary user; the laser path is put back in its safe state at the end:

    python3 tools/laser_sweeps.py --spot 470,348 --bg 1100,700 --out ~/sweeps.csv

Each configuration takes about 25 s (the camera starts from cold each time). Results are printed as they come.
"""
import argparse
import csv
import glob
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import hardware  # noqa: E402

W, H = hardware.WIDTH, hardware.HEIGHT
FRAMES_PER_RUN = 13        # frames taken per configuration at 1 Hz
DISCARD = 6                # frames thrown away at the start of a run (the camera reads high just after it starts)

SWEEPS = {
    # name: list of (label, gain, duty percent, pulse us)
    "gain": [("g%d" % g, g, hardware.LASER_MAX_DUTY_PERCENT, 3) for g in (0, 25, 50, 75, 100)],
    "width": [("p%g" % p, 0, hardware.LASER_MAX_DUTY_PERCENT, p) for p in (3, 5, 10, 20, 50, 100)],
    "current": [("d%d" % d, 0, d, 100) for d in (10, 20, 30, 40, 50, 60)],
}


def patch_values(pixels, cx, cy, r):
    """The pixel values in the (2r+1) x (2r+1) square centred on (cx, cy); `pixels` is the W*H bytes of a frame."""
    vals = []
    for y in range(cy - r, cy + r + 1):
        row = y * W
        vals.extend(pixels[row + cx - r: row + cx + r + 1])
    return vals


def read_pixels(path):
    """The pixel bytes of one of the acquisition's TIFF frames (the pixels start at byte 8)."""
    with open(path, "rb") as f:
        f.seek(8)
        return f.read(W * H)


def analyse_run(run_dir, spot, bg, r=10, discard=DISCARD):
    """Statistics of the frames of a run after the first `discard`: dict with the spot patch mean, the background patch mean, their
    difference (signal), the frame-to-frame std of the spot patch mean, the mean spatial std inside the background patch (the
    noise per pixel), the mean brightest pixel, and the number of frames used. None if no frames remain."""
    files = sorted(glob.glob(os.path.join(str(run_dir), "frame_*.tiff")))[discard:]
    if not files:
        return None
    spot_m, bg_m, bg_sd, peak = [], [], [], []
    for f in files:
        px = read_pixels(f)
        s = patch_values(px, spot[0], spot[1], r)
        b = patch_values(px, bg[0], bg[1], r)
        spot_m.append(statistics.fmean(s))
        bg_m.append(statistics.fmean(b))
        bg_sd.append(statistics.pstdev(b))
        peak.append(max(px))
    sm, bm = statistics.fmean(spot_m), statistics.fmean(bg_m)
    return {"spot": sm, "background": bm, "signal": sm - bm,
            "spot_sd": statistics.stdev(spot_m) if len(spot_m) > 1 else 0.0,
            "pixel_noise": statistics.fmean(bg_sd), "peak": statistics.fmean(peak), "frames": len(files)}


def run_config(label, gain, duty, pulse, exposure_us, offset_us, workdir):
    """Run the acquisition loop for one configuration and return the run folder."""
    out = Path(workdir) / ("sweep_" + label)
    subprocess.run(["rm", "-rf", str(out)])
    subprocess.run([sys.executable, str(HERE / "acquisition.py"), "--rate", "1", "--count", str(FRAMES_PER_RUN),
                    "--laser-duty", str(duty), "--laser-offset-us", str(offset_us), "--laser-pulse-us", str(pulse),
                    "--exposure-us", str(exposure_us), "--gain", str(gain), "--output-dir", str(out)],
                   capture_output=True, timeout=180)
    return out


def point(text):
    x, y = text.split(",")
    return int(x), int(y)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sweep", default="gain,width,current", help="which sweeps to run (default %(default)s)")
    p.add_argument("--spot", type=point, default=(640, 400), help="x,y pixel of the laser spot centre (default 640,400; see aim_helper.py)")
    p.add_argument("--bg", type=point, default=(1100, 700), help="x,y pixel of a background patch away from the spot (default %(default)s)")
    p.add_argument("--radius", type=int, default=10, help="patch half-size in pixels (default %(default)d)")
    p.add_argument("--exposure-us", type=float, default=5000.0, help="camera exposure (default %(default)g)")
    p.add_argument("--offset-us", type=float, default=3000.0,
                   help="laser offset after the trigger; must fall inside the exposure window (default %(default)g)")
    p.add_argument("--workdir", default="/tmp", help="where the short runs are written (default %(default)s)")
    p.add_argument("--out", default=None, help="CSV file for the results")
    args = p.parse_args()
    names = [n.strip() for n in args.sweep.split(",") if n.strip()]
    bad = [n for n in names if n not in SWEEPS]
    if bad:
        p.error("unknown sweep {}; choose from {}".format(", ".join(bad), ", ".join(SWEEPS)))
    for pt in (args.spot, args.bg):
        if not (args.radius <= pt[0] < W - args.radius and args.radius <= pt[1] < H - args.radius):
            p.error("the patches must lie inside the sensor, at least --radius pixels from the edge")
    rows = []
    try:
        for name in names:
            print("== {} sweep".format(name), flush=True)
            for label, gain, duty, pulse in SWEEPS[name]:
                run = run_config(label, gain, duty, pulse, args.exposure_us, args.offset_us, args.workdir)
                r = analyse_run(run, args.spot, args.bg, args.radius)
                if r is None:
                    print("%-6s no frames" % label, flush=True)
                    continue
                print("%-6s gain %3d duty %3d pulse %5g us | spot %6.1f  background %6.1f  signal %+7.1f  spot sd %5.2f  pixel noise %5.2f  "
                      "peak %3.0f  n=%d" % (label, gain, duty, pulse, r["spot"], r["background"], r["signal"], r["spot_sd"],
                                           r["pixel_noise"], r["peak"], r["frames"]), flush=True)
                rows.append(dict(sweep=name, label=label, gain=gain, duty_pct=duty, pulse_us=pulse, **r))
    finally:
        subprocess.run([sys.executable, str(HERE / "hardware.py"), "safe"], capture_output=True)
    if args.out and rows:
        with open(args.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print("wrote", args.out)
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
