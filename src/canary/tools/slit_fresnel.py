#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Collimation check with the printed slit target, by fitting the diffraction pattern of the slits (companion to slit_spacing.py, which picks the slit
centres from the lit regions of the profile).

    python3 slit_fresnel.py 6.9:RUN_NEAR 91.9:RUN_FAR [--slits 2] [--pitch-mm 2.0] [--rows 100:620] [--wavelength-nm 660] [--pixel-um 3]

Each argument is DISTANCE_MM:RUN_FOLDER (frame_*.tiff files from acquisition.py, averaged), the distance being the target membrane's distance from the
sensor surface. Far from the sensor each slit's light is a diffraction pattern, not a band, and the lit region of a pattern is not centred on its slit
(the beam's brightness varies across the pattern), so the centres picked from it can be a per cent or two out. Here the row-averaged profile is fitted
with the Fresnel diffraction of the target's slits in a plane wave at the target's distance z, the slits' coherent fields added:

    I(x) = (a0 + a1 x) |sum over slits of [C(u2) - C(u1) + i (S(u2) - S(u1))]|^2 / 2 + b,   u = (x - edge) sqrt(2 / (lambda z))

with the slit centres and widths, the brightness a0 and its slope a1, the background b and a small blur (the slits are not exactly straight, so
averaging the rows blurs them) as free parameters. C and S are Fresnel integrals. The centres are then the slits' own, whatever the pattern looks
like, and a pattern cut by the edge of the frame still counts. The pitch is the distance between neighbouring centres; the same pair of slits at the
two distances gives the ratio, and with it the radius of curvature R of the wavefront (s(z) = s0 (1 + z / R)).

The target is two slits 0.6 mm wide and 2.0 mm apart (flange_trough.py; --slits 2, the default: one pitch) or the three slits 1.5 mm apart of the fibre jig's target
(--slits 3 --pitch-mm 1.5: two pitches, which the weighted mean combines). The pitch guess only has to be within about 10 % to 15 % of the printed one.

The fit treats the beam as a plane wave at distance z; a wavefront a few per cent from plane changes the effective distance and the pattern's size by
the same few per cent, which moves the centres by far less than that. Needs numpy and scipy.
"""
import argparse
import glob
import math
import os
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares
from scipy.special import fresnel

WIDTH, HEIGHT = 1280, 720
GOOD_RMS_RATIO = 1.15             # a first fit this close to the noise needs no other starts
MAX_NFEV = 250                    # function evaluations per least-squares fit: a fit that has not settled by then is in a wrong valley
N_SLITS = 3                       # the default of the functions below (the fibre jig's target); the command line's default is 2 (the flange trough's target)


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


def blur(y, sigma_px, axis=0):
    """Gaussian blur of y (or of each column of a 2-D array, along `axis`), the ends continued at their last value."""
    if sigma_px < 0.3:
        return y
    return gaussian_filter1d(y, sigma_px, axis=axis, mode="nearest", truncate=4.0)


def centres_of(p, n=N_SLITS):
    """The n slit centres from p = [c_ref, d_0, ..., d_(n-2), ...]: the reference slit (the middle one of three, the first of two) and the pitches d_j between slit j and slit j + 1."""
    ref = (n - 1) // 2
    pitches = list(p[1:n])
    c = [0.0] * n
    c[ref] = p[0]
    for j in range(ref - 1, -1, -1):
        c[j] = c[j + 1] - pitches[j]
    for j in range(ref + 1, n):
        c[j] = c[j - 1] + pitches[j - 1]
    return np.array(c)


def pack_centres(c, n=N_SLITS):
    """The first n parameters of p (the reference centre and the n - 1 pitches) for the slit centres c."""
    return [c[(n - 1) // 2]] + [c[j + 1] - c[j] for j in range(n - 1)]


def model(p, x, z, wavelength, n=N_SLITS):
    """p = [c_ref, d_0 ... d_(n-2), w_0 ... w_(n-1), a0, a1, b, sigma_mm]: the reference slit's centre, the pitches, the widths, the brightness a0 and its slope a1, the background b
    and the blur sigma (all lengths in mm)."""
    c, w = centres_of(p, n), p[n:2 * n]
    a0, a1, b, sigma = p[2 * n], p[2 * n + 1], p[2 * n + 2], p[2 * n + 3]
    y = (a0 + a1 * (x - x.mean())) * np.abs(slit_fields(x, c, w, z, wavelength)) ** 2 / 2.0 + b
    return blur(y, sigma / (x[1] - x[0]))


def jacobian(p, x, z, wavelength, n=N_SLITS):
    """The derivatives of model() with respect to every parameter, as columns (analytic for the slits, the brightness and the background, which needs one evaluation of the Fresnel
    integrals instead of one for each parameter; the blur's own by a small difference). The integrals' derivative is exp(i pi u^2 / 2)."""
    c, w = centres_of(p, n), p[n:2 * n]
    a0, a1, sigma = p[2 * n], p[2 * n + 1], p[2 * n + 3]
    k = math.sqrt(2.0 / (wavelength * z))
    xm = x - x.mean()
    field = np.zeros(len(x), dtype=complex)
    dc, dw = [], []                                   # d field / d centre_j and / d width_j
    for cj, wj in zip(c, w):
        u2, u1 = (x - (cj + wj / 2.0)) * k, (x - (cj - wj / 2.0)) * k
        s2, c2 = fresnel(u2)
        s1, c1 = fresnel(u1)
        field += (c2 - c1) + 1j * (s2 - s1)
        e2, e1 = np.exp(0.5j * math.pi * u2 ** 2), np.exp(0.5j * math.pi * u1 ** 2)
        dc.append(k * (e1 - e2))
        dw.append(-0.5 * k * (e1 + e2))
    amp = a0 + a1 * xm
    inten = np.abs(field) ** 2 / 2.0
    cols = np.empty((len(x), len(p)))
    # parameters 0..n-1 are the reference centre and the pitches: the centres are linear in them
    base = centres_of(p, n)
    for i in range(n):
        q = np.array(p[:n], dtype=float)
        q[i] += 1.0
        dcdp = centres_of(np.concatenate([q, p[n:]]), n) - base
        cols[:, i] = amp * sum(dcdp[j] * np.real(np.conj(field) * dc[j]) for j in range(n))
    for j in range(n):
        cols[:, n + j] = amp * np.real(np.conj(field) * dw[j])
    cols[:, 2 * n] = inten
    cols[:, 2 * n + 1] = xm * inten
    cols[:, 2 * n + 2] = 1.0
    y0 = amp * inten + p[2 * n + 2]
    step = x[1] - x[0]
    dsig = 0.002
    cols[:, 2 * n + 3] = (blur(y0, (sigma + dsig) / step) - blur(y0, max(sigma - dsig, 0.0) / step)) / (dsig + min(dsig, sigma))
    cols[:, :2 * n + 3] = blur(cols[:, :2 * n + 3], sigma / step)
    return cols


def polish(r, x, z, wavelength, profile, lb, ub, scale, n=N_SLITS, sweeps=2):
    """Close to the sensor the fringes at a slit's edges make many shallow valleys in the cost, and a least-squares fit can stop in one with a slit
    a few microns off. This scans each slit's centre and width over a small grid, the others held, a couple of times, and then fits again."""
    q = r.x.copy()
    best = float(np.sum((model(q, x, z, wavelength, n) - profile) ** 2))
    for _ in range(sweeps):
        for i in range(n):
            for dc in np.arange(-0.03, 0.0301, 0.004):
                for dw in np.arange(-0.06, 0.0601, 0.01):
                    t = q.copy()
                    c = centres_of(t, n)
                    c[i] += dc                                   # this slit moves, the others do not: the pitches beside it change
                    t[:n] = pack_centres(c, n)
                    t[n + i] += dw
                    if np.any(t < lb) or np.any(t > ub):
                        continue
                    cost = float(np.sum((model(t, x, z, wavelength, n) - profile) ** 2))
                    if cost < best:
                        best, q = cost, t
    return least_squares(lambda v: model(v, x, z, wavelength, n) - profile, q, jac=lambda v: jacobian(v, x, z, wavelength, n), bounds=(lb, ub), x_scale=scale, max_nfev=MAX_NFEV)


def restarts(r, x, z, wavelength, profile, lb, ub, scale, n, pitch_guess, width_guess):
    """Far from the sensor the pattern of two slits has valleys in the cost where one slit's width has shrunk and the pitch is a little out. This fits again from the best
    result with the widths reset, and with the pitches moved a little either way, and keeps the best."""
    best = r
    for dp in (0.0, -0.04, 0.04, -0.08, 0.08):
        q0 = r.x.copy()
        q0[1:n] = np.clip(q0[1:n] + dp * pitch_guess / 2.0, np.array(lb[1:n]) + 1e-6, np.array(ub[1:n]) - 1e-6)
        q0[n:2 * n] = width_guess
        isig = 2 * n + 3
        for sigma_fixed in (0.05, None):
            lo_b, hi_b = list(lb), list(ub)
            if sigma_fixed is not None:
                q0[isig] = sigma_fixed
                lo_b[isig], hi_b[isig] = sigma_fixed - 1e-9, sigma_fixed + 1e-9
            t = least_squares(lambda q: model(q, x, z, wavelength, n) - profile, q0, jac=lambda q: jacobian(q, x, z, wavelength, n), bounds=(lo_b, hi_b), x_scale=scale, max_nfev=MAX_NFEV)
            q0 = t.x.copy()
        if t.cost < best.cost:
            best = t
    return best


def pitch_limits(pitch_guess):
    """The printed pitch is magnified by a few per cent either way: 1.35 to 1.75 mm for 1.5 mm."""
    return 0.9 * pitch_guess, pitch_guess * 7.0 / 6.0


def fit_profile(profile, z, pixel_mm=0.003, wavelength=0.660e-3, pitch_guess=1.5, width_guess=0.6, n=N_SLITS):
    """Fit the profile; returns (parameters, standard errors, rms residual in grey levels). The reference slit has to be on the sensor, and the first
    guesses are the best three of a grid of positions of n slits pitch_guess apart."""
    x = np.arange(len(profile)) * pixel_mm
    lo, hi = float(np.percentile(profile, 5)), float(np.percentile(profile, 95))
    grid = []
    for c0 in np.arange(0.0, x[-1] + 1e-9, 0.04):
        p0 = np.array([c0] + [pitch_guess] * (n - 1) + [width_guess] * n + [2.0 * (hi - lo), 0.0, lo, 0.02])
        grid.append((float(np.sum((model(p0, x, z, wavelength, n) - profile) ** 2)), c0, p0))
    grid.sort(key=lambda t: t[0])
    starts, used = [], []
    for cost, c0, p0 in grid:                              # the best few starts that are not next to each other
        if all(abs(c0 - u) > 0.3 for u in used):
            starts.append(p0)
            used.append(c0)
        if len(starts) == 3:
            break
    pl0, pl1 = pitch_limits(pitch_guess)
    lb = [0.0] + [pl0] * (n - 1) + [0.2] * n + [0.0, -1e4, 0.0, 0.0]
    ub = [x[-1]] + [pl1] * (n - 1) + [1.3] * n + [1e5, 1e4, 255.0, 0.3]
    scale = [0.05] * n + [0.05] * n + [10, 10, 5, 0.01]
    isig = 2 * n + 3
    m = len(x)

    def run(start, w0):
        q0 = start.copy()
        q0[n:2 * n] = w0
        # first with the blur held large, which smooths away the fine fringes that trap a fit close to the sensor, then with it free
        for sigma_fixed in (0.12, 0.05, None):
            lo_b, hi_b = list(lb), list(ub)
            if sigma_fixed is not None:
                q0[isig] = sigma_fixed
                lo_b[isig], hi_b[isig] = sigma_fixed - 1e-9, sigma_fixed + 1e-9
            r = least_squares(lambda q: model(q, x, z, wavelength, n) - profile, q0, jac=lambda q: jacobian(q, x, z, wavelength, n), bounds=(lo_b, hi_b), x_scale=scale, max_nfev=MAX_NFEV)
            q0 = r.x.copy()
        return r

    fitted = run(starts[0], width_guess)
    if math.sqrt(2.0 * fitted.cost / m) > GOOD_RMS_RATIO * noise_floor(profile):
        # the first fit has not reached the noise: try the other starts and widths, and restart from the best
        for start in starts:
            for w0 in (0.55, 0.65):
                r = run(start, w0)
                if r.cost < fitted.cost:
                    fitted = r
        fitted = restarts(fitted, x, z, wavelength, profile, lb, ub, scale, n, pitch_guess, width_guess)
    fitted = polish(fitted, x, z, wavelength, profile, lb, ub, scale, n)
    k = len(fitted.x)
    rms = math.sqrt(2.0 * fitted.cost / m)
    try:
        cov = np.linalg.inv(fitted.jac.T @ fitted.jac) * (2.0 * fitted.cost / max(m - k, 1))
        err = np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        err = np.full(k, float("nan"))
    return fitted.x, err, rms


def fit_local(profile, start, z, pixel_mm, wavelength, pitch_guess, n=N_SLITS):
    """A fit of the profile at distance z from the parameters `start` (those of a fit at a nearby distance: the slits' centres and widths change little over a few
    millimetres) with the blur free; much faster than fit_profile, which has to find the slits first. Returns (parameters, sum of squared residuals)."""
    x = np.arange(len(profile)) * pixel_mm
    pl0, pl1 = pitch_limits(pitch_guess)
    lb = [0.0] + [pl0] * (n - 1) + [0.2] * n + [0.0, -1e4, 0.0, 0.0]
    ub = [x[-1]] + [pl1] * (n - 1) + [1.3] * n + [1e5, 1e4, 255.0, 0.3]
    scale = [0.05] * n + [0.05] * n + [10, 10, 5, 0.01]
    q0 = np.clip(np.asarray(start, dtype=float), np.array(lb) + 1e-9, np.array(ub) - 1e-9)
    r = least_squares(lambda q: model(q, x, z, wavelength, n) - profile, q0, jac=lambda q: jacobian(q, x, z, wavelength, n), bounds=(lb, ub), x_scale=scale, max_nfev=60)
    return r.x, float(2.0 * r.cost)


SCALE_TOL = 0.02                  # the allowance for the pattern's scale: a distance fitted from the fringes is proportional to pixel^2 / wavelength, so the pixel size and the wavelength
                                  # being a per cent or so out (the fit of the trough's far position, whose distance is known, came out 1.5 % short) moves the far distance by about this


def fit_offset(near, far, pixel_mm, wavelength, pitch_guess, gap_mm, offset_range=(4.0, 24.0), step_mm=1.0, n=N_SLITS, progress=None):
    """The offset from the same target held on the camera window (profile `near`: distance o from the sensor) and on the laser window (profile `far`: o + gap_mm, the gap being
    the distance between the windows' outer faces in air). The two patterns are fitted for the one distance o: for each trial o in offset_range the slits' centres, widths and
    the brightness are fitted to both (from the fit at the neighbouring trial, so each is quick), and the offset is where the summed squared residuals, in units of each
    profile's noise, are least (a parabola through the lowest three). The far pattern carries most of the information: close to the sensor the pattern hardly depends on z.
    Returns a dict: offset_mm, err_mm (the fit's error, the change that raises the summed residual by one noise-variance scaled by the fit's own quality, added in quadrature to the
    scale allowance SCALE_TOL of the far distance; the two parts are err_fit_mm and err_scale_mm), the trials [(o, chi2)], the two
    profiles' fits at the best trial (parameters, residual rms) and their pitches. progress(done, total) is called after each fit."""
    lo, hi = offset_range
    trials = [lo + i * step_mm for i in range(int(round((hi - lo) / step_mm)) + 1)]
    sig = [max(noise_floor(near), 0.5), max(noise_floor(far), 0.5)]
    total = 2 + 2 * (len(trials) - 1)
    done = [0]

    def tick():
        done[0] += 1
        if progress:
            progress(done[0], total)

    mid = len(trials) // 2
    o0 = trials[mid]
    cold = []
    for prof, dz, sg in ((near, 0.0, sig[0]), (far, gap_mm, sig[1])):
        q, _, rms = fit_profile(prof, o0 + dz, pixel_mm, wavelength, pitch_guess=pitch_guess, n=n)
        cold.append(q)
        tick()
    chi = [[None, None] for _ in trials]
    par = [[None, None] for _ in trials]
    for k in range(2):
        prof, dz = (near, 0.0) if k == 0 else (far, gap_mm)
        q, c = fit_local(prof, cold[k], o0 + dz, pixel_mm, wavelength, pitch_guess, n)
        par[mid][k], chi[mid][k] = q, c / sig[k] ** 2
        for order in (range(mid + 1, len(trials)), range(mid - 1, -1, -1)):
            q = par[mid][k]
            for i in order:
                q, c = fit_local(prof, q, trials[i] + dz, pixel_mm, wavelength, pitch_guess, n)
                par[i][k], chi[i][k] = q, c / sig[k] ** 2
                tick()
    tot = [a + b for a, b in chi]
    j = int(np.argmin(tot))
    m = len(near) + len(far)
    dof = max(m - 2 * (2 * n + 4) - 1, 1)
    scale = max(tot[j] / dof, 1.0)
    lo_i = min(max(j - 1, 0), len(trials) - 3)
    xs, ys = np.array(trials[lo_i:lo_i + 3]), np.array(tot[lo_i:lo_i + 3])
    a, b, c0 = np.polyfit(xs, ys, 2)
    if a > 0:
        best = float(-b / (2.0 * a))
        best = min(max(best, xs[0]), xs[-1])
        err = float(math.sqrt(scale / a))                 # chi2 rises by `scale` (one noise-variance of the fit) for a change of err
    else:
        best, err = float(trials[j]), float("nan")
    err_fit = err
    err_scale = SCALE_TOL * (best + gap_mm)
    err = float(math.hypot(err_fit, err_scale))
    at_edge = j in (0, len(trials) - 1)
    pitches = [float(par[j][k][1]) for k in range(2)]
    rms = [math.sqrt(chi[j][k] * sig[k] ** 2 / len(prof_)) for k, prof_ in enumerate((near, far))]
    return {"offset_mm": best, "err_mm": err, "err_fit_mm": err_fit, "err_scale_mm": err_scale, "trials": [(trials[i], float(tot[i])) for i in range(len(trials))], "at_edge": bool(at_edge), "pitches_mm": pitches, "rms": rms,
            "noise": sig, "chi2_per_dof": float(tot[j] / dof), "params": [[float(v) for v in par[j][k]] for k in range(2)], "trial_best": trials[j]}


def noise_floor(profile):
    """The noise (grey levels rms) of a profile, from how far each point is from the mean of its neighbours (a median, so the slits' edges do not count)."""
    d = profile[1:-1] - 0.5 * (profile[:-2] + profile[2:])
    return float(np.median(np.abs(d - np.median(d))) * 1.4826 / math.sqrt(1.5))


def bin_profile(profile, pixel_mm, factor):
    """The profile in bins of `factor` pixels (whole bins only), and the bin's width in mm: a fit of 12 um bins is as good as one of 3 um pixels (the Fresnel
    zones are 80 um or wider) and takes a sixteenth of the time."""
    if factor <= 1:
        return profile, pixel_mm
    n = len(profile) // factor
    return profile[:n * factor].reshape(n, factor).mean(axis=1), pixel_mm * factor


def radius(r, z_near, z_far):
    """Radius of curvature (mm) from the pitch ratio far / near: s = s0 (1 + z / R); None for a ratio of exactly 1."""
    return None if r == 1.0 else (z_far - z_near * r) / (r - 1.0)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+", metavar="DISTANCE_MM:RUN_FOLDER")
    p.add_argument("--slits", type=int, choices=(2, 3), default=2, help="slits in the target: 2 (the flange trough's, default) or 3 (the fibre jig's)")
    p.add_argument("--pitch-mm", type=float, default=None, help="the printed pitch, the fit's first guess (default 2.0 for two slits, 1.5 for three)")
    p.add_argument("--rows", default="100:620", help="rows averaged for the profile, FIRST:LAST (default 100:620)")
    p.add_argument("--wavelength-nm", type=float, default=660.0)
    p.add_argument("--pixel-um", type=float, default=3.0)
    a = p.parse_args(argv)
    n = a.slits
    pitch_guess = a.pitch_mm if a.pitch_mm else (2.0 if n == 2 else 1.5)
    r0, r1 = (int(v) for v in a.rows.split(":"))
    results = []
    print("distance  frames  slit centres (mm)             pitches (mm)         widths (mm)            blur   rms")
    for spec in a.runs:
        try:
            z_s, folder = spec.split(":", 1)
            z = float(z_s)
        except ValueError:
            p.error("expected DISTANCE_MM:RUN_FOLDER, got " + spec)
        profile, nf = mean_profile(folder, (r0, r1))
        q, err, rms = fit_profile(profile, z, a.pixel_um / 1000.0, a.wavelength_nm * 1e-6, pitch_guess=pitch_guess, n=n)
        c = centres_of(q, n)
        pitch = np.array(q[1:n])
        pitch_err = np.array(err[1:n])
        print("  %6.1f  %3d     %s    %s    %s   %.3f  %.2f" % (
            z, nf, " ".join("%7.4f" % v for v in c), " ".join("%.4f+-%.4f" % (v, e) for v, e in zip(pitch, pitch_err)),
            " ".join("%.3f" % v for v in q[n:2 * n]), q[2 * n + 3], rms))
        results.append((z, pitch, pitch_err))
    if len(results) >= 2:
        (zn, pn, en), (zf, pf, ef) = min(results, key=lambda t: t[0]), max(results, key=lambda t: t[0])
        print("\nfar / near, %s:" % ("the one pair of slits" if n == 2 else "slit pair by slit pair, and the mean of the pairs"))
        ratios = []
        for i in range(n - 1):
            r = pf[i] / pn[i]
            e = r * math.hypot(ef[i] / pf[i], en[i] / pn[i])
            ratios.append((r, e))
            R = radius(r, zn, zf)
            print("  slits %d and %d: %.4f +- %.4f    R = %s m" % (i + 1, i + 2, r, e, "%+.1f" % (R / 1000.0) if R is not None else "infinite"))
        if len(ratios) > 1:
            w = np.array([1.0 / e ** 2 for r, e in ratios])
            rm = float(np.sum(w * np.array([r for r, e in ratios])) / w.sum())
            R = radius(rm, zn, zf)
            print("  weighted mean: %.4f +- %.4f    R = %s m" % (rm, 1.0 / math.sqrt(w.sum()), "%+.1f" % (R / 1000.0) if R is not None else "infinite"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
