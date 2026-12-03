"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The collimation page's service (issue #5): measures the slit pitch of the two-slit target (flange trough, hardware/mechanical/parts/test-jigs) at one
position at a time, and turns two or more positions into a report on the beam and on the collimator's focus screws (collimation.py).

A measurement is one background job: it starts the live camera with the laser (live.py, so the same camera lock, laser current and pulse width, time
limits and safe state), takes FRAMES frames and averages them, stops the camera (the laser is on only for those few seconds), makes the row-averaged
profile of the slits, and fits it in a separate process (collimate_fit.py: tens of seconds on the board). The page polls status() meanwhile. The
measurements, the rounds (a round ends when the screws have been turned and the far positions are measured again: the nearest position is kept, because the focus screws
hardly change it) and the report are kept in memory for the page to come back to after a reload, and a report can be saved as JSON.

Needs numpy and scipy (preview._numpy; ~/canary-pylib on the board).
"""
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import collimation
from camera_lock import CameraBusy
from web import preview

REPORTS_DIR = "/var/lib/canary/collimation"
FRAMES = 20                    # frames averaged for a measurement (4 s at 5 Hz)
FRAMES_LIMITS = (5, 100)
PREVIEW_SKIP_FRAMES = 1        # frames of the running preview dropped before a measurement's frames are taken
ROWS = (100, 620)              # the rows of the frame averaged into the profile (the slits are vertical; the sensor is 720 rows high)
BIN = 4                        # profile points are averages of this many pixels: 12 um points fit as well as 3 um ones in a sixteenth of the time
START_TIMEOUT_S = 45.0
FRAME_TIMEOUT_S = 15.0
FIT_TIMEOUT_S = 420.0
MIN_CONTRAST = 2.0             # grey levels between the brightest and darkest of the profile below which there is no pattern to fit
CONTRAST_NOISE = 10.0          # ... or fewer times the profile's noise
SATURATED_LEVEL = 250
SATURATED_WARN_PCT = 1.0
RMS_WARN_FRACTION = 0.08       # a fit whose residual is more than this fraction of the profile's modulation does not match the model well,
RMS_REJECT_FRACTION = 0.25     # and one above this is left out of the report
TILT_BANDS = 6                 # row bands whose pattern positions give the rotation of the target about the optical axis
TILT_MAX_SHIFT_PX = 60         # the largest sideways shift between two bands searched for
TILT_MIN_CORR = 0.4            # the weakest band-to-band correlation that still counts as a measured shift
TILT_APPLY_PX = 0.3            # the pattern's total sideways drift over the rows used, below which the rows are not sheared
TILT_WARN_DEG = 2.0            # a rotation above this means the target is not seated square in its groove
VIEW_BIN = 2                   # the live preview is shown at 1/2 size (640 x 360): enough to judge the rotation, and a fifth of the data
VIEW_PERCENTILES = (1.0, 99.7)  # the grey levels reported under the preview (the picture itself is not stretched: it shows the camera's values as recorded)
VIEW_TILT_FRAMES = 8           # frames whose rotations are averaged for the readout
PITCH_WARN_PCT = 8.0           # the printed pitch is within a few per cent of the design's
WORKER = Path(__file__).resolve().parent / "collimate_fit.py"


def estimate_tilt(mean, np, rows=ROWS):
    """The slope of the slit pattern's sideways drift per row (pixels per row; positive: the pattern moves right going down the image) and the correlation
    of the weakest band, from the positions of the pattern in TILT_BANDS bands of rows. None if the pattern cannot be followed. The rotation of the
    target about the optical axis is atan(slope)."""
    r0, r1 = rows
    edges = np.linspace(r0, r1, TILT_BANDS + 1).astype(int)
    prof = []
    for a, b in zip(edges[:-1], edges[1:]):
        p = mean[a:b].mean(axis=0).astype(float)
        k = np.ones(51) / 51.0
        p = p - np.convolve(p, k, mode="same")          # the illumination's slow variation out, the fringes and edges left
        prof.append(p[60:-60])
    n = len(prof[0])
    ref = prof[TILT_BANDS // 2]
    size = 1 << (2 * n - 1).bit_length()
    fref = np.fft.rfft(ref, size)
    centres, shifts, corr = [], [], 1.0
    for i, p in enumerate(prof):
        cc = np.fft.irfft(np.conj(fref) * np.fft.rfft(p, size), size)
        norm = float(np.sqrt((ref ** 2).sum() * (p ** 2).sum())) or 1.0
        lags = np.concatenate([np.arange(0, TILT_MAX_SHIFT_PX + 1), np.arange(-TILT_MAX_SHIFT_PX, 0)])
        vals = np.concatenate([cc[:TILT_MAX_SHIFT_PX + 1], cc[size - TILT_MAX_SHIFT_PX:]]) / norm
        j = int(np.argmax(vals))
        corr = min(corr, float(vals[j]))
        # parabolic interpolation of the peak (neighbours taken from the full correlation)
        lag = int(lags[j])
        y0, y1, y2 = cc[(lag - 1) % size], cc[lag % size], cc[(lag + 1) % size]
        den = y0 - 2.0 * y1 + y2
        shifts.append(lag + (0.5 * (y0 - y2) / den if den < 0 else 0.0))
        centres.append(0.5 * (edges[i] + edges[i + 1]))
    if corr < TILT_MIN_CORR:
        return None, corr
    slope = float(np.polyfit(np.array(centres), np.array(shifts), 1)[0])
    return slope, corr


def png_gray(img, np):
    """An 8-bit grey PNG (bytes) of the 2-D uint8 array `img`."""
    h, w = img.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), img], axis=1).tobytes()

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b"")


def deskew(mean, slope, np, rows=ROWS):
    """The rows `rows` of `mean` with each row shifted sideways so that a pattern drifting `slope` pixels per row lines up, averaged into one profile."""
    r0, r1 = rows
    x = np.arange(mean.shape[1], dtype=float)
    mid = 0.5 * (r0 + r1)
    acc = np.zeros(mean.shape[1])
    for r in range(r0, r1):
        acc += np.interp(x + slope * (r - mid), x, mean[r].astype(float))
    return acc / (r1 - r0)


class CollimateBusy(CameraBusy):
    """A measurement is already running."""


class MeasureFailed(Exception):
    """A measurement could not be made: the text is for the page."""


def run_fit(request, timeout=FIT_TIMEOUT_S):
    """The fit in a separate process: the result dict of collimate_fit.py."""
    try:
        done = subprocess.run([sys.executable, str(WORKER)], input=json.dumps(request).encode(), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise MeasureFailed("the fit took more than {:.0f} s and was stopped".format(timeout))
    try:
        out = json.loads(done.stdout.decode())
    except ValueError:
        raise MeasureFailed("the fit failed: {}".format(done.stderr.decode(errors="replace").strip()[-300:] or "no result"))
    if not out.get("ok"):
        raise MeasureFailed("the fit failed: {}".format(out.get("error", "unknown error")))
    return out


class CollimationService:
    def __init__(self, live, defaults=None, fit_runner=run_fit, reports_dir=REPORTS_DIR, clock=time.time, frames=FRAMES, poll_s=0.1):
        self.live = live
        self.defaults = defaults or (lambda: {"pixel_um": preview.DEFAULTS["pixel_um"], "wavelength_nm": preview.DEFAULTS["wavelength_nm"]})
        self.fit_runner = fit_runner
        self.reports_dir = reports_dir
        self.clock = clock
        self.frames = frames
        self.poll_s = poll_s
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = None
        self._job = None
        self._pcid = None              # the connection id of the running live preview
        self._pend = None              # why the last preview ended, if it did not end by being stopped
        self._vlock = threading.Lock()
        self._view = None              # the latest preview frame: {"png", "info"}
        self._levels = None
        self._tilts = []
        self._clear()

    def _clear(self):
        self.spacing = collimation.DEFAULT_SPACING
        self.round = 0
        self.meas = {}                 # label -> the current round's result
        self.history = []              # one line for each finished round
        self._job = None

    # -- what the page asks -------------------------------------------------------------------------------------------------
    def info(self):
        try:
            preview._numpy()
            ok, reason = True, None
        except preview.PreviewUnavailable as exc:
            ok, reason = False, str(exc)
        return {"available": ok, "reason": reason, "spacings": [collimation.layout(s) for s in collimation.SPACINGS], "default_spacing": collimation.DEFAULT_SPACING,
                "frames": self.frames, "frames_limits": list(FRAMES_LIMITS),
                "constants": {"f_eff_mm": collimation.F_EFF_MM, "mm_per_turn": collimation.SCREW_MM_PER_TURN, "good_mm": collimation.GOOD_MM, "fair_mm": collimation.FAIR_MM,
                              "slit_pitch_mm": collimation.SLIT_PITCH_MM},
                "laser": self._laser_settings(), "reports": self.reports()}

    def _laser_settings(self):
        try:
            return self.live.status()["laser_settings"]
        except Exception:
            return None

    def status(self):
        with self._lock:
            job = dict(self._job) if self._job else None
            meas = [dict(m) for m in self.meas.values()]
            spacing, rnd, history = self.spacing, self.round, list(self.history)
        report = None
        usable = [m for m in meas if m.get("pitch_mm") and not m.get("rejected")]
        if len(usable) >= 2:
            try:
                report = collimation.analyse(usable)
                report["advice"] = collimation.advice(report)
            except ValueError as exc:
                report = {"error": str(exc)}
        return {"job": job, "spacing": spacing, "round": rnd, "measurements": sorted(meas, key=lambda m: m["z_mm"]), "report": report, "history": history,
                "layout": collimation.layout(spacing), "laser": self._laser_settings(), "preview": self._preview_status()}

    # -- the measurements ---------------------------------------------------------------------------------------------------
    def measure(self, spacing, label, frames=None):
        """Start measuring the target in groove `label` with the camera flange in groove `spacing`. CollimateBusy if one is running; ValueError for a position that does not exist."""
        pos = collimation.position(int(spacing), str(label))
        frames = self.frames if frames is None else int(frames)
        if not FRAMES_LIMITS[0] <= frames <= FRAMES_LIMITS[1]:
            raise ValueError("frames must be between {} and {}".format(*FRAMES_LIMITS))
        self._begin(pos, int(spacing), frames)

    def _begin(self, pos, spacing, frames):
        preview._numpy()
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
            cid = self._pcid
            if not cid or not self._preview_running(cid):
                raise ValueError("start the live preview and check the alignment first: a measurement uses the running preview")
            if spacing != self.spacing:
                self._clear()
                self.spacing = spacing
            self._cancel.clear()
            self._job = {"label": pos["label"], "phase": "starting", "frames": 0, "target_frames": frames, "error": None, "started": self.clock(),
                         "message": "Taking frames from the live preview"}
            self._thread = threading.Thread(target=self._run, args=(pos, frames, cid), daemon=True, name="collimate")
            self._thread.start()

    def cancel(self):
        self._cancel.set()

    def new_round(self):
        """The screws have been turned: keep the nearest position's measurement and drop the others, to be measured again."""
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
            self._end_round()

    def _end_round(self):
        usable = [m for m in self.meas.values() if m.get("pitch_mm") and not m.get("rejected")]
        if len(usable) >= 2:
            a = collimation.analyse(usable)
            self.history.append({"round": self.round, "near": a["near"], "far": a["far"], "ratio": a["ratio"], "ratio_err": a["ratio_err"], "move_mm": a["move_mm"],
                                 "move_err_mm": a["move_err_mm"], "turns": a["turns"], "direction": a["direction"], "verdict": a["verdict"]})
        if self.meas:
            near = min(self.meas.values(), key=lambda m: m["z_mm"])
            self.meas = {near["label"]: dict(near, carried=True)}
        self.round += 1
        self._job = None

    def reset(self):
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
            self._clear()

    def _set_job(self, **kw):
        with self._lock:
            if self._job is not None:
                self._job.update(kw)

    def _run(self, pos, frames, cid):
        label = pos["label"]
        try:
            mean = self._capture(frames, cid)
            if self._cancel.is_set():
                raise MeasureFailed("cancelled")
            self._set_job(phase="fitting", message="Fitting the slit pattern (this takes up to a minute)")
            result = self._analyse(mean, pos, frames)
            with self._lock:
                self.meas[label] = result
                self._job = dict(self._job, phase="done", message="Done", error=None)
        except MeasureFailed as exc:
            self._set_job(phase="error", error=str(exc), message=str(exc))
        except CameraBusy as exc:
            self._set_job(phase="error", error=str(exc), message=str(exc))
        except Exception as exc:
            self._set_job(phase="error", error="the measurement failed: {}".format(exc), message="the measurement failed: {}".format(exc))

    def _capture(self, frames, cid):
        """The mean of `frames` frames of the running live preview `cid` (a float32 array); the camera and the laser are stopped at the end."""
        np, _ = preview._numpy()
        try:
            st = self.live.status(cid)
            if st["state"] != "running":
                raise MeasureFailed(st.get("error") or st.get("ended") or "the live preview is not running")
            if not st["laser"]:
                raise MeasureFailed("the laser is off: its current is 0 (set it on the Config page)")
            self._set_job(phase="capturing", message="Taking frames with the laser on")
            acc, got, seen, skipped = None, 0, st["frame_id"], 0
            last = time.monotonic()
            while got < frames:
                if self._cancel.is_set():
                    raise MeasureFailed("cancelled")
                fid, y, _ = self.live.frame()
                if y is not None and fid != seen:
                    seen, last = fid, time.monotonic()
                    if skipped < PREVIEW_SKIP_FRAMES:
                        skipped += 1
                    else:
                        if acc is None:
                            acc = np.zeros(y.shape, np.float32)
                        acc += y
                        got += 1
                        self._set_job(frames=got)
                elif time.monotonic() - last > FRAME_TIMEOUT_S:
                    raise MeasureFailed("no frame arrived within {:.0f} s".format(FRAME_TIMEOUT_S))
                st = self.live.status(cid)        # keeps the session's owner heard from
                if st["state"] != "running":
                    raise MeasureFailed(st.get("error") or st.get("ended") or "the camera stopped")
                time.sleep(self.poll_s)
            return acc / np.float32(got)
        finally:
            self._stop_camera(cid, "the preview stops when a measurement is taken: start it again for the next position")

    def _stop_camera(self, cid, why=None):
        try:
            self.live.stop(cid)
        except Exception:
            pass
        end = time.monotonic() + 20.0
        while self.live.state != "stopped" and time.monotonic() < end:
            time.sleep(self.poll_s)
        with self._vlock:
            if self._pcid == cid:
                self._pcid = None
                self._pend = why

    # -- the live preview -------------------------------------------------------------------------------------------------------
    def _preview_running(self, cid):
        try:
            st = self.live.status(cid)
        except Exception:
            return False
        return st["state"] == "running" and bool(st["laser"])

    def preview_start(self):
        """Start the camera with the laser pulsing, for the live preview. CameraBusy if the camera is in use, ValueError if the laser is off."""
        preview._numpy()
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
            with self._vlock:
                if self._pcid:
                    return
                cid = "col" + secrets.token_hex(4)
                self.live.start(cid, laser=True)
                self._pcid, self._pend, self._view, self._levels, self._tilts = cid, None, None, None, []

    def preview_stop(self):
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
        cid = self._pcid
        if cid:
            self._stop_camera(cid)

    @property
    def preview_png(self):
        with self._vlock:
            return self._view["png"] if self._view else None

    def _preview_status(self):
        """The preview's state for the page, with the latest frame's description (made here, once for each new frame)."""
        with self._vlock:
            cid = self._pcid
            out = {"active": False, "state": "stopped", "laser": False, "fps": 0.0, "message": self._pend}
            if cid:
                try:
                    st = self.live.status(cid)
                except Exception:
                    st = None
                if st is None or st["state"] == "stopped":
                    self._pend = (st or {}).get("error") or (st or {}).get("ended") or "the live preview stopped"
                    self._pcid = None
                    out["message"] = self._pend
                else:
                    out.update(active=True, state=st["state"], laser=bool(st["laser"]), fps=st.get("fps") or 0.0)
                    if st["state"] == "running":
                        fid, y, _ = self.live.frame()
                        if y is not None and (self._view is None or self._view["info"]["id"] != fid):
                            self._make_view(fid, y)
            out["frame"] = self._view["info"] if self._view else None
            return out

    def _make_view(self, fid, y):
        np, _ = preview._numpy()
        h, w = y.shape
        b = VIEW_BIN
        small = y[:h // b * b, :w // b * b].reshape(h // b, b, w // b, b).mean(axis=(1, 3))
        lo, hi = (float(v) for v in np.percentile(small, VIEW_PERCENTILES))
        img = np.clip(np.rint(small), 0, 255).astype(np.uint8)         # as recorded (the 2 x 2 averages), no contrast stretch
        try:
            slope, _ = estimate_tilt(y.astype(np.float32), np)
        except Exception:
            slope = None
        if slope is not None:
            self._tilts = (self._tilts + [float(np.degrees(np.arctan(slope)))])[-VIEW_TILT_FRAMES:]
        pixel_mm = self.defaults()["pixel_um"] / 1000.0
        half = collimation.SLIT_PITCH_MM / 2.0 / (w * pixel_mm)          # half the slits' spacing as a fraction of the frame's width
        info = {"id": fid, "width": img.shape[1], "height": img.shape[0], "lo": lo, "hi": hi, "lines": [0.5 - half, 0.5 + half],
                "tilt_deg": sum(self._tilts) / len(self._tilts) if self._tilts else None,
                "time": datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%H:%M:%S UTC")}
        self._view = {"png": png_gray(img, np), "info": info}

    def _profile(self, mean, label):
        """The row-averaged profile of the mean frame (the rows sheared to undo the target's rotation, in bins of BIN pixels) as (profile, step_mm, tilt_deg, quality); MeasureFailed if
        there is no slit pattern in it."""
        np, _ = preview._numpy()
        d = self.defaults()
        pixel_mm = d["pixel_um"] / 1000.0
        slope, tilt_corr = estimate_tilt(mean, np)
        tilt_deg = None if slope is None else float(np.degrees(np.arctan(slope)))
        if slope is not None and abs(slope) * (ROWS[1] - ROWS[0]) >= TILT_APPLY_PX:
            rows = deskew(mean, slope, np)
        else:
            rows = mean[ROWS[0]:ROWS[1]].mean(axis=0).astype(float)
        n = len(rows) // BIN
        profile = rows[:n * BIN].reshape(n, BIN).mean(axis=1)
        step = pixel_mm * BIN
        lo, hi = float(np.percentile(profile, 5)), float(np.percentile(profile, 95))
        d1 = profile[1:-1] - 0.5 * (profile[:-2] + profile[2:])
        noise = float(np.median(np.abs(d1 - np.median(d1))) * 1.4826 / (1.5 ** 0.5))
        contrast = hi - lo
        quality = {"mean_level": float(profile.mean()), "contrast": contrast, "level_hi": hi, "noise": noise, "saturated_pct": float((profile >= SATURATED_LEVEL).mean() * 100.0)}
        if contrast < max(MIN_CONTRAST, CONTRAST_NOISE * noise):
            raise MeasureFailed("no slit pattern: the image varies by only {:.1f} grey levels. Check that the target is in {} with the laser flange's light "
                                "reaching it, or raise the laser pulse width on the Config page.".format(contrast, label))
        return profile, step, tilt_deg, quality

    def _analyse(self, mean, pos, frames):
        np, _ = preview._numpy()
        d = self.defaults()
        profile, step, tilt_deg, quality = self._profile(mean, "groove " + pos["label"])
        contrast = quality["contrast"]
        t0 = time.monotonic()
        fit = self.fit_runner({"profile": [round(float(v), 3) for v in profile], "z_mm": pos["z_mm"], "pixel_mm": step, "wavelength_nm": d["wavelength_nm"],
                               "pitch_mm": collimation.SLIT_PITCH_MM, "slits": 2})
        fit_s = time.monotonic() - t0
        warnings = []
        if quality["saturated_pct"] > SATURATED_WARN_PCT:
            warnings.append("{:.1f} % of the profile is saturated: lower the laser pulse width on the Config page".format(quality["saturated_pct"]))
        if fit["at_limit"]:
            warnings.append("the fitted pitch is at the edge of the range the fit allows: check that this is the two-slit target and that it stands square to the beam")
        elif abs(fit["pitch_mm"] / collimation.SLIT_PITCH_MM - 1.0) * 100.0 > PITCH_WARN_PCT:
            warnings.append("the pitch is {:.2f} mm, {:.0f} % from the expected {:.3f} mm".format(fit["pitch_mm"], (fit["pitch_mm"] / collimation.SLIT_PITCH_MM - 1.0) * 100.0, collimation.SLIT_PITCH_MM))
        if tilt_deg is not None and abs(tilt_deg) > TILT_WARN_DEG:
            warnings.append("the pattern is rotated {:.1f} degrees about the optical axis: check that the target is seated square in its groove (the rows are sheared to correct it)".format(tilt_deg))
        rejected = bool(fit["at_limit"] or fit["rms"] > RMS_REJECT_FRACTION * contrast)
        if rejected:
            warnings.append("left out of the report: the slit pattern was not found (the fit leaves {:.0f} % of the pattern's variation unexplained). Check the target, its position and the laser's aim, then measure again".format(100.0 * fit["rms"] / contrast))
        elif fit["rms"] > RMS_WARN_FRACTION * contrast:
            warnings.append("the pattern does not match the fit well (the fit leaves {:.0f} % of the pattern's variation unexplained): the pitch is less certain than its error suggests".format(100.0 * fit["rms"] / contrast))
        if min(fit["centres_mm"]) < 0.05 or max(fit["centres_mm"]) > step * len(profile) - 0.05:
            warnings.append("a slit is at the edge of the image: move the target or the beam so that both slits are in the frame")
        cos_t = 1.0 if tilt_deg is None else float(np.cos(np.radians(tilt_deg)))        # the pitch across the slits, not along the sensor's rows
        return {"label": pos["label"], "spacing": self.spacing, "round": self.round, "z_mm": pos["z_mm"], "lens_mm": pos["lens_mm"], "pitch_mm": fit["pitch_mm"] * cos_t,
                "pitch_err_mm": fit["pitch_err_mm"] * cos_t, "pitch_x_mm": fit["pitch_mm"], "tilt_deg": tilt_deg, "centres_mm": fit["centres_mm"], "widths_mm": fit["widths_mm"], "blur_mm": fit["blur_mm"], "rms": fit["rms"], "noise": fit["noise"],
                "frames": frames, "quality": quality, "warnings": warnings, "rejected": rejected, "fit_s": round(fit_s, 1), "step_mm": step, "profile": [round(float(v), 2) for v in profile], "curve": fit["curve"],
                "time": datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), "carried": False}

    # -- saved reports --------------------------------------------------------------------------------------------------------
    def save(self, note=""):
        """Write the report as JSON to the reports folder; returns its file name."""
        st = self.status()
        if not st["report"] or "error" in st["report"]:
            raise ValueError("there is no report to save: two positions have to be measured")
        history = list(st["history"])
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        doc = {"saved": now.strftime("%Y-%m-%d %H:%M:%S UTC"), "instrument": socket.gethostname(), "note": str(note)[:500], "spacing": st["spacing"], "layout": st["layout"],
               "round": st["round"], "laser": st["laser"], "report": st["report"], "measurements": st["measurements"], "history": history,
               "constants": self.info()["constants"]}
        os.makedirs(self.reports_dir, exist_ok=True)
        name = "collimation_{}.json".format(now.strftime("%Y%m%d_%H%M%SZ"))
        tmp = os.path.join(self.reports_dir, name + ".new")
        with open(tmp, "w") as f:
            json.dump(doc, f, indent=1)
        os.replace(tmp, os.path.join(self.reports_dir, name))
        return name

    def reports(self):
        try:
            return sorted((n for n in os.listdir(self.reports_dir) if n.startswith("collimation_") and n.endswith(".json")), reverse=True)
        except OSError:
            return []

    def report_path(self, name):
        if name not in self.reports():
            raise FileNotFoundError(name)
        return os.path.join(self.reports_dir, name)
