#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Collimation check with the printed slit target (fibre_jig.py, part `target`): the spacing of the target's slits in frames of the bare sensor
(no lens), taken with the target at two or more distances from the sensor.

    python3 slit_spacing.py 25:RUN25 55:RUN55 105:RUN105 [--pixel-um 3] [--rows 100:620]

Each argument is DISTANCE_MM:RUN_FOLDER (a folder of frame_*.tiff files from acquisition.py; every frame is used), the distance being the
membrane's distance from the sensor surface. A divergent beam throws a shadow that grows in proportion to its distance from the source, so
the slits' spacing on the sensor is s(z) = s0 (1 + z / R) for a wavefront of radius of curvature R at the target's plane (R > 0 diverging, R < 0
converging, no change with z for a collimated beam). The pitch is the distance between the centres of neighbouring slits' lit regions in the
row-averaged profile (the default, --method centres): close to the sensor a slit is a clean bright band, far from it a diffraction pattern with lobes,
and either way the middle of the lit region is the middle of the slit, whatever its width (printed slits are not all the same width).
--method edges takes the pitch from the distances between slit edges of the same kind instead, which only works while the bands are clean. The pitch
is then fitted against the distance. The slits in view differ with distance (the sensor sees a few millimetres), so the pitch is the mean over the
neighbouring pairs wholly in the frame; check the printed centres when the number of pairs changes.

A slit that is not wholly in the frame (cut off by the sensor's edge) is skipped. Prints the edge positions, the pitch at each distance (mean
and spread over frames), the fit and the radius of curvature R with its uncertainty. It needs numpy only. Frames stored with orientation=rot180
are read as they are: the spacing does not depend on the orientation.
"""
import argparse
import glob
import math
import os
import sys

import numpy as np

WIDTH, HEIGHT = 1280, 720
PIXEL_UM = 3.0
SMOOTH_PX = 5
SIDE_PX = 40         # the part of each side of an edge averaged for its dark and lit levels
GAP_PX = 25          # skipped beside the edge itself, which is blurred
MIN_CONTRAST = 10.0  # grey levels between the dark and lit parts of a frame; less is noise (no slits in the beam)


def read_frame(path):
    with open(path, "rb") as f:
        raw = f.read()
    return np.frombuffer(raw, dtype=np.uint8, count=WIDTH * HEIGHT, offset=8).reshape(HEIGHT, WIDTH).astype(float)


def profile(img, rows):
    """Column profile: the mean over the rows, lightly smoothed."""
    p = img[rows[0]:rows[1]].mean(axis=0)
    k = np.ones(SMOOTH_PX) / SMOOTH_PX
    return np.convolve(np.pad(p, SMOOTH_PX, mode="edge"), k, mode="same")[SMOOTH_PX:-SMOOTH_PX]


def find_edges(p):
    """([rising edge x ...], [falling edge x ...]) in pixels (sub-pixel): where the profile crosses the middle between the levels each side of
    a transition between a dark region and a lit one."""
    lo, hi = np.percentile(p, 5), np.percentile(p, 95)
    if hi - lo < MIN_CONTRAST:
        return [], []
    thresh = (lo + hi) / 2.0
    above = p > thresh
    rising, falling = [], []
    for i in np.nonzero(above[1:] != above[:-1])[0]:
        rise = above[i + 1]
        a = max(0, i - GAP_PX - SIDE_PX), max(0, i - GAP_PX)                 # the side before the crossing
        b = min(len(p), i + 1 + GAP_PX), min(len(p), i + 1 + GAP_PX + SIDE_PX)  # and after it
        if a[1] - a[0] < SIDE_PX // 2 or b[1] - b[0] < SIDE_PX // 2:
            continue                                                         # too close to the frame's edge to know the level
        dark_side, lit_side = (a, b) if rise else (b, a)
        dark, lit = np.median(p[dark_side[0]:dark_side[1]]), np.median(p[lit_side[0]:lit_side[1]])
        if lit - dark < 0.25 * (hi - lo):
            continue                                                         # a ripple, not an edge
        mid = (dark + lit) / 2.0
        j = i
        step = 1 if rise else -1
        # refine: the crossing of the local middle level, searched around the first one
        for k in range(max(1, i - 30), min(len(p) - 1, i + 30)):
            if (p[k] - mid) * (p[k + 1] - mid) <= 0 and (p[k + 1] - p[k]) * step > 0:
                j = k + (mid - p[k]) / (p[k + 1] - p[k]) if p[k + 1] != p[k] else k
                break
        (rising if rise else falling).append(float(j) + 0.5)
    return rising, falling


def regions(p):
    """[(first, last), ...] pixels of each lit region of the (more smoothed) profile that does not touch the frame's edge."""
    q = np.convolve(np.pad(p, 10, mode="edge"), np.ones(15) / 15, mode="same")[10:-10]
    lo, hi = np.percentile(q, 5), np.percentile(q, 95)
    if hi - lo < MIN_CONTRAST:
        return []
    above = q > lo + 0.3 * (hi - lo)
    out, start = [], None
    for i, a in enumerate(above):
        if a and start is None:
            start = i
        elif not a and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(above) - 1))
    return [(a, b) for a, b in out if a > 5 and b < len(p) - 6 and b - a > 20]


def centre_pitch(p):
    """(pitch in pixels, the number of neighbouring slits that gave it) from the distances between the centres of the lit regions that are wholly
    in the frame; (None, 0) with fewer than two. A slit's centre is the middle of its lit region, which is the middle of its bright band close
    to the sensor and of its diffraction pattern (two or more lobes) far from it, so the unequal widths of printed slits do not matter."""
    reg = regions(p)
    centres = [(a + b) / 2.0 for a, b in reg]
    diffs = [b - a for a, b in zip(centres, centres[1:])]
    return (float(np.mean(diffs)), len(diffs)) if diffs else (None, 0)


def pitch(rising, falling):
    """Mean distance between neighbouring edges of the same kind, pixels, and how many distances went into it; None with fewer than two edges of a kind."""
    diffs = [b - a for edges in (rising, falling) for a, b in zip(edges, edges[1:])]
    return (float(np.mean(diffs)), len(diffs)) if diffs else (None, 0)


def run_pitches(folder, rows, method="centres"):
    """For each frame in the folder: (pitch in pixels, rising edges, falling edges); frames with no pitch are left out. The edges are listed
    for the "edges" method and are the lit regions' centres (as rising, with no falling edges) for "centres"."""
    files = sorted(glob.glob(os.path.join(os.path.expanduser(folder), "frame_*.tiff")))
    if not files:
        raise SystemExit("no frame_*.tiff files in " + folder)
    out = []
    for f in files:
        prof = profile(read_frame(f), rows)
        if method == "centres":
            pt, n = centre_pitch(prof)
            r, fl = [(a + b) / 2.0 for a, b in regions(prof)], []
        else:
            r, fl = find_edges(prof)
            pt, n = pitch(r, fl)
        if pt is not None:
            out.append((pt, r, fl))
    return out, len(files)


def fit(zs, ss):
    """Least-squares s = s0 (1 + z / R): returns s0, 1/R (per mm), and their standard errors (a line fit; the error from the scatter of the points)."""
    zs, ss = np.asarray(zs, float), np.asarray(ss, float)
    A = np.vstack([np.ones_like(zs), zs]).T
    coef, res, *_ = np.linalg.lstsq(A, ss, rcond=None)
    a, b = coef
    n = len(zs)
    if n > 2:
        sigma2 = float(np.sum((ss - A @ coef) ** 2) / (n - 2))
        cov = sigma2 * np.linalg.inv(A.T @ A)
        ea, eb = math.sqrt(cov[0, 0]), math.sqrt(cov[1, 1])
    else:
        ea = eb = float("nan")
    return a, b / a, ea, eb / a if a else float("nan")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+", metavar="DISTANCE_MM:RUN_FOLDER")
    p.add_argument("--pixel-um", type=float, default=PIXEL_UM)
    p.add_argument("--method", choices=("centres", "edges"), default="centres", help="how the pitch is found (default centres)")
    p.add_argument("--rows", default="100:620", help="the rows averaged for the profile, FIRST:LAST (default 100:620)")
    a = p.parse_args(argv)
    r0, r1 = (int(x) for x in a.rows.split(":"))
    zs, ss, sds = [], [], []
    print("distance  frames used   lit regions' centres or edges (rising | falling), pixels, in the first frame   pitch (mm)  spread")
    for spec in a.runs:
        try:
            z_s, folder = spec.split(":", 1)
            z = float(z_s)
        except ValueError:
            p.error("expected DISTANCE_MM:RUN_FOLDER, got " + spec)
        res, n = run_pitches(folder, (r0, r1), a.method)
        if not res:
            print("  %6.1f mm  0 of %d: no slits found" % (z, n))
            continue
        pitches = np.array([x[0] for x in res]) * a.pixel_um / 1000.0
        first = res[0]
        print("  %6.1f mm  %2d of %2d      %-56s  %8.4f    %.4f" % (
            z, len(res), n, " ".join("%.1f" % x for x in first[1]) + " | " + " ".join("%.1f" % x for x in first[2]), pitches.mean(), pitches.std()))
        zs.append(z); ss.append(float(pitches.mean())); sds.append(float(pitches.std()))
    if len(zs) < 2:
        print("\nneed the slits found at two distances at least (found %d)" % len(zs))
        return 1
    s0, inv_r, es0, einv_r = fit(zs, ss)
    print("\npitch at the sensor (z = 0): %.4f mm" % s0)
    print("pitch ratio, farthest to nearest: %.5f over %.1f mm" % (ss[int(np.argmax(zs))] / ss[int(np.argmin(zs))], max(zs) - min(zs)))
    print("1 / R = %+.5f per m (diverging if positive)" % (inv_r * 1000.0) + ("   +- %.5f" % (einv_r * 1000.0) if not math.isnan(einv_r) else ""))
    if abs(inv_r) > 1e-9:
        print("radius of curvature R = %+.1f m" % (1.0 / inv_r / 1000.0))
    else:
        print("no change of pitch with distance: R is very large")
    return 0


if __name__ == "__main__":
    sys.exit(main())
