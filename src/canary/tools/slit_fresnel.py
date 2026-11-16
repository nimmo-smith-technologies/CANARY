#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Collimation check with the printed slit target, by fitting the diffraction pattern of the slits (companion to slit_spacing.py, which picks the slit
centres from the lit regions of the profile).

    python3 slit_fresnel.py 6.9:RUN_NEAR 91.9:RUN_FAR [--rows 100:620] [--wavelength-nm 660] [--pixel-um 3]

Each argument is DISTANCE_MM:RUN_FOLDER (frame_*.tiff files from acquisition.py, averaged), the distance being the target membrane's distance from the
sensor surface. Far from the sensor each slit's light is a diffraction pattern, not a band, and the lit region of a pattern is not centred on its slit
(the beam's brightness varies across the pattern), so the centres picked from it can be a per cent or two out. Here the row-averaged profile is fitted
with the Fresnel diffraction of three slits in a plane wave at the target's distance z, the slits' coherent fields added:

    I(x) = (a0 + a1 x) |sum over slits of [C(u2) - C(u1) + i (S(u2) - S(u1))]|^2 / 2 + b,   u = (x - edge) sqrt(2 / (lambda z))

with the three slit centres and widths, the brightness a0 and its slope a1, the background b and a small blur (the slits are not exactly straight, so
averaging the rows blurs them) as free parameters. C and S are Fresnel integrals. The centres are then the slits' own, whatever the pattern looks
like, and a pattern cut by the edge of the frame still counts. The pitch is the distance between neighbouring centres; the same pair of slits at the
two distances gives the ratio, and with it the radius of curvature R of the wavefront (s(z) = s0 (1 + z / R)).

The fit treats the beam as a plane wave at distance z; a wavefront a few per cent from plane changes the effective distance and the pattern's size by
the same few per cent, which moves the centres by far less than that. Needs numpy and scipy.
"""
import argparse
import glob
import math
import os
import sys

import numpy as np
from scipy.optimize import least_squares
from scipy.special import fresnel

WIDTH, HEIGHT = 1280, 720
N_SLITS = 3


def read_frame(path):
    with open(path, "rb") as f:
        raw = f.read()
    return np.frombuffer(raw, dtype=np.uint8, count=WIDTH * HEIGHT, offset=8).reshape(HEIGHT, WIDTH).astype(float)


def mean_profile(folder, rows):
    """Row-averaged profile of the mean of the folder's frames, and the number of frames."""
    files = sorted(glob.glob(os.path.join(os.path.expanduser(folder), "frame_*.tiff")))
    if not files:
        raise SystemExit("no frame_*.tiff files in " + folder)
    m = np.mean([read_frame(f) for f in files], axis=0)
    return m[rows[0]:rows[1]].mean(axis=0), len(files)


def slit_fields(x, centres, widths, z, wavelength):
    """Complex amplitude at x (mm) of the Fresnel diffraction of slits (centres and widths in mm) at distance z (mm)."""
    k = math.sqrt(2.0 / (wavelength * z))
    u = np.zeros(len(x), dtype=complex)
    for c, w in zip(centres, widths):
        s2, c2 = fresnel((x - (c + w / 2.0)) * k)
        s1, c1 = fresnel((x - (c - w / 2.0)) * k)
        u += (c2 - c1) + 1j * (s2 - s1)
    return u


def blur(y, sigma_px):
    if sigma_px < 0.3:
        return y
    r = int(4 * sigma_px) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma_px) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(y, r, mode="edge"), k, mode="valid")


def centres_of(p):
    """The three slit centres from p = [c2, d1, d2, ...]: the middle slit, and the pitches to its left and right neighbours."""
    return np.array([p[0] - p[1], p[0], p[0] + p[2]])


def model(p, x, z, wavelength):
    """p = [c2, d1, d2, w1, w2, w3, a0, a1, b, sigma_mm]: the middle slit's centre, the two pitches, the three widths, the brightness a0 and its
    slope a1, the background b and the blur sigma (all lengths in mm)."""
    c, w = centres_of(p), p[N_SLITS:2 * N_SLITS]
    a0, a1, b, sigma = p[6], p[7], p[8], p[9]
    y = (a0 + a1 * (x - x.mean())) * np.abs(slit_fields(x, c, w, z, wavelength)) ** 2 / 2.0 + b
    return blur(y, sigma / (x[1] - x[0]))


def polish(r, x, z, wavelength, profile, lb, ub, scale, sweeps=2):
    """Close to the sensor the fringes at a slit's edges make many shallow valleys in the cost, and a least-squares fit can stop in one with a slit
    a few microns off. This scans each slit's centre and width over a small grid, the others held, a couple of times, and then fits again."""
    q = r.x.copy()
    best = float(np.sum((model(q, x, z, wavelength) - profile) ** 2))
    for _ in range(sweeps):
        for i in range(N_SLITS):
            for dc in np.arange(-0.03, 0.0301, 0.004):
                for dw in np.arange(-0.06, 0.0601, 0.01):
                    t = q.copy()
                    if i == 0:
                        t[0] += dc; t[1] -= dc               # slit 1 moves, the middle one does not: its pitch changes
                    elif i == 1:
                        t[0] += dc; t[1] += dc; t[2] -= dc   # the middle slit moves, its neighbours do not
                    else:
                        t[2] += dc
                    t[N_SLITS + i] += dw
                    if np.any(t < lb) or np.any(t > ub):
                        continue
                    c = float(np.sum((model(t, x, z, wavelength) - profile) ** 2))
                    if c < best:
                        best, q = c, t
    return least_squares(lambda v: model(v, x, z, wavelength) - profile, q, bounds=(lb, ub), x_scale=scale)


PITCH_LIMITS = (1.35, 1.75)       # mm: the printed pitch is 1.5, magnified by a few per cent either way


def fit_profile(profile, z, pixel_mm=0.003, wavelength=0.660e-3, pitch_guess=1.5, width_guess=0.6):
    """Fit the profile; returns (parameters, standard errors, rms residual in grey levels). The middle slit has to be on the sensor, and the first
    guesses are the best three of a grid of positions of three slits pitch_guess apart."""
    x = np.arange(len(profile)) * pixel_mm
    lo, hi = float(np.percentile(profile, 5)), float(np.percentile(profile, 95))
    grid = []
    for c0 in np.arange(0.0, x[-1] + 1e-9, 0.04):
        p0 = np.array([c0, pitch_guess, pitch_guess] + [width_guess] * N_SLITS + [2.0 * (hi - lo), 0.0, lo, 0.02])
        grid.append((float(np.sum((model(p0, x, z, wavelength) - profile) ** 2)), c0, p0))
    grid.sort(key=lambda t: t[0])
    starts, used = [], []
    for cost, c0, p0 in grid:                              # the best few starts that are not next to each other
        if all(abs(c0 - u) > 0.3 for u in used):
            starts.append(p0)
            used.append(c0)
        if len(starts) == 3:
            break
    lb = [0.0, PITCH_LIMITS[0], PITCH_LIMITS[0]] + [0.2] * N_SLITS + [0.0, -1e4, 0.0, 0.0]
    ub = [x[-1], PITCH_LIMITS[1], PITCH_LIMITS[1]] + [1.3] * N_SLITS + [1e5, 1e4, 255.0, 0.3]
    scale = [0.05] * 3 + [0.05] * 3 + [10, 10, 5, 0.01]
    fitted = None
    for start in starts:
        for w0 in (0.55, 0.65):
            q0 = start.copy()
            q0[N_SLITS:2 * N_SLITS] = w0
            # first with the blur held large, which smooths away the fine fringes that trap a fit close to the sensor, then with it free
            for sigma_fixed in (0.12, 0.05, None):
                lo_b, hi_b = list(lb), list(ub)
                if sigma_fixed is not None:
                    q0[9] = sigma_fixed
                    lo_b[9], hi_b[9] = sigma_fixed - 1e-9, sigma_fixed + 1e-9
                r = least_squares(lambda q: model(q, x, z, wavelength) - profile, q0, bounds=(lo_b, hi_b), x_scale=scale)
                q0 = r.x.copy()
            if fitted is None or r.cost < fitted.cost:
                fitted = r
    fitted = polish(fitted, x, z, wavelength, profile, lb, ub, scale)
    n, k = len(x), len(fitted.x)
    rms = math.sqrt(2.0 * fitted.cost / n)
    try:
        cov = np.linalg.inv(fitted.jac.T @ fitted.jac) * (2.0 * fitted.cost / max(n - k, 1))
        err = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        err = np.full(k, float("nan"))
    return fitted.x, err, rms


def radius(r, z_near, z_far):
    """Radius of curvature (mm) from the pitch ratio far / near: s = s0 (1 + z / R); None for a ratio of exactly 1."""
    return None if r == 1.0 else (z_far - z_near * r) / (r - 1.0)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+", metavar="DISTANCE_MM:RUN_FOLDER")
    p.add_argument("--rows", default="100:620", help="rows averaged for the profile, FIRST:LAST (default 100:620)")
    p.add_argument("--wavelength-nm", type=float, default=660.0)
    p.add_argument("--pixel-um", type=float, default=3.0)
    a = p.parse_args(argv)
    r0, r1 = (int(v) for v in a.rows.split(":"))
    results = []
    print("distance  frames  slit centres (mm)             pitches (mm)         widths (mm)            blur   rms")
    for spec in a.runs:
        try:
            z_s, folder = spec.split(":", 1)
            z = float(z_s)
        except ValueError:
            p.error("expected DISTANCE_MM:RUN_FOLDER, got " + spec)
        profile, n = mean_profile(folder, (r0, r1))
        q, err, rms = fit_profile(profile, z, a.pixel_um / 1000.0, a.wavelength_nm * 1e-6)
        c = centres_of(q)
        pitch = np.array([q[1], q[2]])
        pitch_err = np.array([err[1], err[2]])
        print("  %6.1f  %3d     %s    %s    %s   %.3f  %.2f" % (
            z, n, " ".join("%7.4f" % v for v in c), " ".join("%.4f+-%.4f" % (v, e) for v, e in zip(pitch, pitch_err)),
            " ".join("%.3f" % v for v in q[N_SLITS:2 * N_SLITS]), q[9], rms))
        results.append((z, pitch, pitch_err))
    if len(results) >= 2:
        (zn, pn, en), (zf, pf, ef) = min(results, key=lambda t: t[0]), max(results, key=lambda t: t[0])
        print("\nfar / near, slit pair by slit pair, and the mean of the pairs:")
        ratios = []
        for i in range(N_SLITS - 1):
            r = pf[i] / pn[i]
            e = r * math.hypot(ef[i] / pf[i], en[i] / pn[i])
            ratios.append((r, e))
            R = radius(r, zn, zf)
            print("  slits %d and %d: %.4f +- %.4f    R = %s m" % (i + 1, i + 2, r, e, "%+.1f" % (R / 1000.0) if R is not None else "infinite"))
        w = np.array([1.0 / e ** 2 for r, e in ratios])
        rm = float(np.sum(w * np.array([r for r, e in ratios])) / w.sum())
        R = radius(rm, zn, zf)
        print("  weighted mean: %.4f +- %.4f    R = %s m" % (rm, 1.0 / math.sqrt(w.sum()), "%+.1f" % (R / 1000.0) if R is not None else "infinite"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
