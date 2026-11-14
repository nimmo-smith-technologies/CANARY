#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Direction of the beam leaving a fibre connector, from frames of the bare sensor taken at several distances from the fibre tip (the
fibre test jig: connector in its keyed seat, carriage on the rail, camera head on the sensor). The beam centre is found in each
frame; the centre moves linearly with distance, and the slope gives the angle between the beam and the connector's axis and the
direction of that deviation relative to the key.

    python3 beam_direction_fit.py 5:RUN5 10:RUN10 15:RUN15 [--flip-x] [--flip-y] [--rotate-deg R] [--plot beam.png]

Each argument is DISTANCE_MM:RUN_FOLDER (a folder of frame_*.tiff files from acquisition.py; every frame in it is used). The distance is
the fibre-tip to sensor distance; an error in it moves the intercept, not the slope.

The centre of a beam in a frame is found by fitting an elliptical Gaussian (any orientation) to the pixels that are not saturated, so
that saturation at the beam's core and clipping by the edges of the sensor do not bias the centre (a plain centroid is pulled towards
the middle of the frame); it needs the centre to be on the sensor and enough of the beam's wings to be unsaturated. A real beam is
not exactly Gaussian, so check the spread over frames and the residual of the line fit. It needs numpy only.

Axes. The frame is 1280 x 720 pixels (the top 720 rows of the sensor; the sensor's centre, row 400, is inside them). The image's x
runs right and y runs down. The result is given in the jig's frame as seen by an observer behind the fibre looking along the beam:
u to the right, v up, and the direction as a clock angle (0 = up, which is the key side of the connector in the jig; 90 = right).
Converting the image axes to the jig's: --flip-x and --flip-y mirror the image's right and up directions first, then --rotate-deg
rotates the result counterclockwise. Frames stored with orientation=rot180 in their metadata (as seen from the camera end) are turned back
to the sensor's own readout first. For the sensor's readout, shadows of tape on the bare sensor (2026-11-14) gave: --flip-y, no x flip,
no rotation. With no flags the image axes are taken as the jig's.

Prints: the beam centre at each distance (mean and spread over frames), the fit, the deviation angle and its clock direction, the
beam's position at the fibre tip (the intercept), and the residuals.
"""
import argparse
import glob
import math
import os
import re
import sys

import numpy as np

WIDTH, HEIGHT = 1280, 720
CENTRE = (640.0, 400.0)       # the sensor's centre in frame pixel coordinates
PIXEL_UM_DEFAULT = 3.0
SATURATED = 224          # the camera clips at 225


def read_frame(path):
    """Returns (pixels as a HEIGHT x WIDTH float array, pixel pitch in micrometres)."""
    with open(path, "rb") as f:
        raw = f.read()
    px = np.frombuffer(raw, dtype=np.uint8, count=WIDTH * HEIGHT, offset=8).reshape(HEIGHT, WIDTH).astype(float)
    meta = raw[8 + WIDTH * HEIGHT:]
    if b"orientation=rot180" in meta:      # stored as seen from the camera end: turn back to the sensor's own readout (the centre is then (640, 400))
        px = px[::-1, ::-1]
    m = re.search(rb"pixel_um=([0-9.]+)", meta)
    return px, float(m.group(1)) if m else PIXEL_UM_DEFAULT


BIN = 4


def _binned(img):
    h, w = (img.shape[0] // BIN) * BIN, (img.shape[1] // BIN) * BIN
    blocks = img[:h, :w].reshape(h // BIN, BIN, w // BIN, BIN)
    return blocks.mean(axis=(1, 3)), blocks.max(axis=(1, 3))


def _model(p, xx, yy):
    a, x0, y0, sx, sy, th, off = p
    c, s = math.cos(th), math.sin(th)
    xr, yr = (xx - x0) * c + (yy - y0) * s, -(xx - x0) * s + (yy - y0) * c
    return a * np.exp(-0.5 * ((xr / sx) ** 2 + (yr / sy) ** 2)) + off


def beam_centre(img, iterations=60):
    """Centre (x, y) in frame pixels, from a Gaussian fitted to the unsaturated pixels; also the count of saturated pixels. None if no beam."""
    mean, top = _binned(img)
    bg = float(np.median(mean))
    peak = float(mean.max()) - bg
    if peak < 8:
        return None
    ok = top < SATURATED
    if ok.sum() < 200:
        return None
    hh, ww = mean.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(float)
    half = (mean - bg) > 0.5 * peak
    if half.sum() < 2:
        return None
    ys, xs = np.nonzero(half)
    r_half = max(math.sqrt(half.sum() / math.pi), 1.5)
    amp = peak if (top >= SATURATED).sum() == 0 else 3.0 * peak
    p = np.array([amp, xs.mean(), ys.mean(), r_half / 1.177, r_half / 1.177, 0.0, bg])
    xd, yd, zd = xx[ok], yy[ok], mean[ok]

    def resid(q):
        return _model(q, xd, yd) - zd

    def clip(q):
        q = q.copy()
        q[0] = max(q[0], 1.0); q[3] = min(max(q[3], 1.0), 2000.0); q[4] = min(max(q[4], 1.0), 2000.0)
        return q

    lam, r0 = 1e-2, resid(p)
    cost = float(r0 @ r0)
    for _ in range(iterations):
        J = np.empty((len(r0), len(p)))
        for k in range(len(p)):
            step = 1e-4 * max(abs(p[k]), 1.0)
            q = p.copy(); q[k] += step
            J[:, k] = (resid(q) - r0) / step
        A, g = J.T @ J, J.T @ r0
        for _try in range(10):
            try:
                dp = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            q = clip(p + dp)
            rq = resid(q)
            cq = float(rq @ rq)
            if cq < cost:
                p, r0, cost, lam = q, rq, cq, lam * 0.3
                break
            lam *= 10
        else:
            break
        if np.max(np.abs(dp[1:3])) < 1e-3:
            break
    x0 = (p[1] + 0.5) * BIN - 0.5          # back to frame pixel coordinates (bin centres)
    y0 = (p[2] + 0.5) * BIN - 0.5
    if not (0 <= x0 < WIDTH and 0 <= y0 < HEIGHT):
        return None
    return x0, y0, int((img >= SATURATED).sum())


def run_centres(folder):
    """List of (x_mm, y_mm_down) of the beam centre relative to the sensor centre for each frame in the folder, and the pixel pitch."""
    files = sorted(glob.glob(os.path.join(os.path.expanduser(folder), "frame_*.tiff")))
    if not files:
        raise SystemExit("no frame_*.tiff files in " + folder)
    out, pitch = [], PIXEL_UM_DEFAULT
    for f in files:
        img, pitch = read_frame(f)
        c = beam_centre(img)
        if c is not None:
            out.append(((c[0] - CENTRE[0]) * pitch / 1000.0, (c[1] - CENTRE[1]) * pitch / 1000.0))
    return out, len(files)


def to_jig(x_mm, y_down_mm, flip_x=False, flip_y=False, rotate_deg=0.0):
    """Image (x right, y down) to the jig's (u right, v up) as seen looking along the beam."""
    u, v = (-x_mm if flip_x else x_mm), (y_down_mm if flip_y else -y_down_mm)
    r = math.radians(rotate_deg)
    return u * math.cos(r) - v * math.sin(r), u * math.sin(r) + v * math.cos(r)


def fit_line(d, y):
    """Least-squares y = a + b d; returns a, b and the residuals."""
    d, y = np.asarray(d, float), np.asarray(y, float)
    b, a = np.polyfit(d, y, 1)
    return a, b, y - (a + b * d)


def analyse(points, flip_x=False, flip_y=False, rotate_deg=0.0):
    """points: {distance_mm: [(x_mm, y_down_mm), ...]}. Returns a dict of the results."""
    ds, us, vs = [], [], []
    for d in sorted(points):
        for (x, y) in points[d]:
            u, v = to_jig(x, y, flip_x, flip_y, rotate_deg)
            ds.append(d); us.append(u); vs.append(v)
    u0, su, ru = fit_line(ds, us)
    v0, sv, rv = fit_line(ds, vs)
    angle = math.degrees(math.atan(math.hypot(su, sv)))
    clock = math.degrees(math.atan2(su, sv)) % 360.0
    return dict(u0=u0, v0=v0, su=su, sv=sv, angle_deg=angle, clock_deg=clock,
                rms_mm=math.sqrt(float(np.mean(np.concatenate([ru, rv]) ** 2))), n=len(ds))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+", metavar="DISTANCE_MM:RUN_FOLDER")
    p.add_argument("--flip-x", action="store_true", help="mirror the image's right direction")
    p.add_argument("--flip-y", action="store_true", help="mirror the image's up direction")
    p.add_argument("--rotate-deg", type=float, default=0.0, help="then rotate counterclockwise by this many degrees (default 0)")
    p.add_argument("--plot", default=None, help="write a plot of the beam centre against distance to this file (needs matplotlib)")
    a = p.parse_args(argv)
    points = {}
    print("distance  frames used   centre in the jig frame (u right, v up), mm   spread")
    for spec in a.runs:
        try:
            d_s, folder = spec.split(":", 1)
            d = float(d_s)
        except ValueError:
            p.error("expected DISTANCE_MM:RUN_FOLDER, got " + spec)
        pts, n = run_centres(folder)
        if not pts:
            print("  %5.1f mm  0 of %d: no beam found (too dim, or off the sensor)" % (d, n))
            continue
        points[d] = pts
        uv = np.array([to_jig(x, y, a.flip_x, a.flip_y, a.rotate_deg) for x, y in pts])
        print("  %5.1f mm  %2d of %2d      u %+7.3f  v %+7.3f                     %.3f mm" % (
            d, len(pts), n, uv[:, 0].mean(), uv[:, 1].mean(), float(np.hypot(*uv.std(axis=0)))))
    if len(points) < 3:
        print("\nneed the beam found at three distances at least to fit (found %d)" % len(points))
        return 1
    r = analyse(points, a.flip_x, a.flip_y, a.rotate_deg)
    print("\nbeam axis at the fibre tip (intercept): u %+.3f mm, v %+.3f mm from the sensor's centre" % (r["u0"], r["v0"]))
    print("slope: u %+.4f, v %+.4f mm per mm" % (r["su"], r["sv"]))
    print("deviation from the connector's axis: %.2f degrees, towards %.0f degrees clock angle (0 = up/key side, 90 = right, looking along the beam)" % (
        r["angle_deg"], r["clock_deg"]))
    print("fit residual: %.3f mm rms over %d frames" % (r["rms_mm"], r["n"]))
    if r["rms_mm"] > 0.05:
        print("warning: the residual is large; the centre is not moving in a straight line (distances wrong, connector moved, or beam clipped)")
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(6, 4))
        for d in sorted(points):
            uv = np.array([to_jig(x, y, a.flip_x, a.flip_y, a.rotate_deg) for x, y in points[d]])
            ax.plot([d] * len(uv), uv[:, 0], "b.", [d] * len(uv), uv[:, 1], "r.")
        dd = np.array([min(points), max(points)])
        ax.plot(dd, r["u0"] + r["su"] * dd, "b-", label="u (right)")
        ax.plot(dd, r["v0"] + r["sv"] * dd, "r-", label="v (up)")
        ax.set_xlabel("distance from the fibre tip (mm)"); ax.set_ylabel("beam centre (mm)"); ax.legend(); ax.grid(True)
        fig.tight_layout(); fig.savefig(a.plot, dpi=120)
        print("plot written to " + a.plot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
