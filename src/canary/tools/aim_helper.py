#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Aiming aid for the laser: while an acquisition with the laser on is running (for example
`python3 acquisition.py --rate 5 --count 3000 --laser-duty 100 --laser-offset-us 3000 --laser-pulse-us 100 --exposure-us 5000`),
this prints, about once a second, how bright the newest frame is and where the laser spot is: the mean, the brightest pixel and its
position, how many pixels are clearly above the background, and the centroid of those pixels. The frames are 1280 x 720 pixels (the top
720 rows of the sensor's 1280 x 800, 3.84 x 2.16 mm); the sensor's centre, row 400, is inside them,
so a centred spot has its centroid near (640, 400). Run it in a second terminal on the board, as the canary user:

    python3 tools/aim_helper.py            # the newest run in /srv/canary/data
    python3 tools/aim_helper.py --run /srv/canary/data/20261020T201327

Reads the pixels straight out of the TIFF files (they sit at byte 8, 1280 x 720 bytes) so it needs nothing but Python.
"""
import argparse
import glob
import os
import sys
import time

WIDTH, HEIGHT = 1280, 720
PIXELS = WIDTH * HEIGHT


def newest_run(root="/srv/canary/data"):
    runs = sorted(glob.glob(os.path.join(root, "2026*")) + glob.glob(os.path.join(root, "20[3-9]*")), key=os.path.getmtime)
    return runs[-1] if runs else None


def newest_frame(run):
    """The second newest frame file (the newest may still be being written)."""
    files = sorted(glob.glob(os.path.join(run, "frame_*.tiff")))
    return files[-2] if len(files) >= 2 else None


def read_pixels(path):
    with open(path, "rb") as f:
        f.seek(8)
        data = f.read(PIXELS)
    return data if len(data) == PIXELS else None


def analyse(data, margin=20):
    """Mean, brightest pixel and where, the count of pixels more than `margin` levels above the median row-sampled background,
    and the centroid of those pixels (None if there are none)."""
    mean = sum(data) / len(data)
    bg = sorted(data[::997])[len(data[::997]) // 2]
    peak = max(data)
    at = data.index(peak)
    thr = bg + margin
    idx = [i for i, b in enumerate(data) if b > thr]
    centroid = None
    if idx:
        centroid = (sum(i % WIDTH for i in idx) / len(idx), sum(i // WIDTH for i in idx) / len(idx))
    return {"mean": mean, "background": bg, "peak": peak, "peak_at": (at % WIDTH, at // WIDTH), "lit": len(idx), "centroid": centroid}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", default=None, help="run folder (default the newest in /srv/canary/data)")
    p.add_argument("--interval", type=float, default=1.0, help="seconds between readings (default %(default)g)")
    p.add_argument("--margin", type=int, default=20, help="levels above the background that count as lit (default %(default)d)")
    args = p.parse_args()
    run = args.run or newest_run()
    if not run:
        print("no run folder found")
        return 1
    print("watching", run, "(Ctrl-C to stop)")
    last = None
    try:
        while True:
            f = newest_frame(run)
            if f and f != last:
                data = read_pixels(f)
                if data:
                    r = analyse(data, args.margin)
                    last = f
                    c = "none" if r["centroid"] is None else "({:.0f}, {:.0f})".format(*r["centroid"])
                    print("{}  mean {:6.1f}  background {:3d}  peak {:3d} at ({}, {})  lit pixels {:7d}  centroid {}".format(
                        time.strftime("%H:%M:%S"), r["mean"], r["background"], r["peak"], r["peak_at"][0], r["peak_at"][1],
                        r["lit"], c), flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
