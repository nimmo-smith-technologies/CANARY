"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The offset page's service: finds the reconstruction offset (the air-equivalent distance from the sensor to the front of the sample volume, which is the outside face of the camera's
window) with the two-slit target of the collimation procedure, made to stand on a window inside the sample volume (hardware/mechanical/parts/test-jigs/offset_target.py).

Two positions are measured with the 50 mm spine fitted and the volume in air, the target in the same orientation at both (its flat slit face towards the camera, its recessed
side towards the laser): on the camera window (the slit membrane is on the window, so its distance from the sensor is the offset o) and on the laser window (the plate's
recessed side is on the window, so the membrane is one plate thickness in front of it: o plus the path length setting, which is the distance between the windows' outer
faces, less TARGET_T_MM). Each position takes the frames of a live preview with the laser on, like a
collimation measurement (collimate.py, whose preview, capture and profile this service uses). The two slit patterns are then fitted together for the one distance o
(tools/slit_fresnel.py fit_offset(), in a separate process: offset_fit.py): neither the target's printed pitch nor its slit widths have to be known. The result is saved on the
instrument (auxdata.save_offset) when the user accepts it, and is then written into every image as offset_mm.

Needs numpy and scipy (preview._numpy; ~/canary-pylib on the board).
"""
import json
import math
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import auxdata
import collimation
import optics
from camera_lock import CameraBusy
from web import collimate, preview
from web.collimate import CollimateBusy, MeasureFailed

POSITIONS = {"camera": "on the camera window", "laser": "on the laser window"}
TARGET_T_MM = 3.0              # the offset target's thickness (offset_target.py PLATE_T: keep the two in step): on the laser window the membrane is this far in front of the window
MIN_GAP_MM = 40.0              # the card needs the 50 mm spine: with a shorter gap the two patterns are too alike to tell the distance
RANGE_MM = (4.0, 24.0)         # the offsets tried
STEP_MM = 1.0
FIT_TIMEOUT_S = 600.0
PITCH_WARN_PCT = 1.5           # the two positions' fitted pitches are of the same target, so they differ only by the fit's error
CONTRAST_GOOD = 40.0           # the pattern's variation (5th to 95th percentile of the profile, grey levels) from which a measurement is judged bright enough (starting values: a pattern of
CONTRAST_TARGET = 100.0        # about 100 grey levels fitted to 3 to 4 % of its contrast in the first measurement with the target)
LEVEL_HIGH = 230.0             # the brightest parts (95th percentile) above which the pulse is judged too long: close to the camera's top level of 255
LEVEL_TARGET = 200.0
ADVICE_VERSION = 2             # the wording and rules of exposure_advice(): the page works out the advice again for a saved report made with another version (offset.js keeps the same rules)
PULSE_STEP_US = 0.04           # the Config page's steps
DUTY_FLOOR_PERCENT = 25.0      # the lowest current advised: the laser's threshold is about a quarter of the ceiling (15 mA of the 56 mA at 60 %), where its output is no longer in proportion
ERR_WARN_MM = 2.0              # an offset known to no better than this
RMS_WARN_FRACTION = collimate.RMS_WARN_FRACTION     # a fit leaving more than this fraction of the pattern's contrast (its 5th to 95th percentile range) does not match the model well, as on the collimation page
WORKER = Path(__file__).resolve().parent / "offset_fit.py"


def name_key(k):
    return ("camera", "laser")[k]


def run_fit(request, timeout=FIT_TIMEOUT_S):
    """The fit in a separate process: the result dict of offset_fit.py."""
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


def advice_constants():
    """The numbers of exposure_advice() for the page, which works out the advice again for a saved report that has none (or an older version) from its stored profile and laser settings."""
    return {"version": ADVICE_VERSION, "contrast_good": CONTRAST_GOOD, "contrast_target": CONTRAST_TARGET, "level_high": LEVEL_HIGH, "level_target": LEVEL_TARGET, "pulse_step_us": PULSE_STEP_US,
            "duty_floor_percent": DUTY_FLOOR_PERCENT, "pulse_limits_us": list(optics.LIMITS["laser_pulse_us"]), "duty_max_percent": optics.LIMITS["laser_duty"][1],
            "saturated_warn_pct": collimate.SATURATED_WARN_PCT, "rms_warn_fraction": RMS_WARN_FRACTION}


def exposure_advice(quality, pulse_us, duty_percent=None):
    """How well the laser's settings suited a measurement: {"status": "good", "dim" or "bright", "text", "duty_percent": the current to try or None, "pulse_us": the width to try or
    None}. The pattern's contrast and level scale about in proportion to the pulse width and (roughly: the laser has a threshold current, so a change of current acts a little
    more strongly than this) to the current, the camera's gain staying 0. The pulse is what freezes the particles, so it is kept as short as possible: more light comes from
    the current first and from a longer pulse only once the current is at its ceiling, and less light from a shorter pulse first and from a lower current only once the pulse is
    at its minimum."""
    plo, phi = optics.LIMITS["laser_pulse_us"]
    dlo, dhi = DUTY_FLOOR_PERCENT, optics.LIMITS["laser_duty"][1]
    contrast, top, sat = quality["contrast"], quality.get("level_hi", 0.0), quality["saturated_pct"]
    known = pulse_us is not None and duty_percent is not None and duty_percent > 0

    def half_up(x):                                         # as JavaScript's Math.round, which offset.js uses for the same rules
        return int(math.floor(x + 0.5))

    def pulse(w):
        return round(min(max(half_up(w / PULSE_STEP_US) * PULSE_STEP_US, plo), phi), 2)

    def brighter(factor):                                   # (duty, pulse) for `factor` times the light: the current first
        d = min(duty_percent * factor, dhi)
        left = factor * duty_percent / d
        return half_up(d), (pulse(pulse_us * left) if left > 1.02 else pulse_us)

    def dimmer(factor):                                     # the pulse first
        w = pulse(pulse_us * factor)
        left = factor * pulse_us / w
        return (half_up(max(duty_percent * left, dlo)) if left < 0.98 else duty_percent), w

    def change(d, w):
        parts = []
        if d != duty_percent:
            parts.append("the laser current to about {:g} %".format(d))
        if w != pulse_us:
            parts.append("the pulse width to about {:g} us".format(w))
        return " and ".join(parts)
    now = "" if not known else " (now {:g} % and {:g} us)".format(duty_percent, pulse_us)
    if sat > collimate.SATURATED_WARN_PCT or top > LEVEL_HIGH:
        text = "too bright: the brightest parts reach {:.0f} of 255 and {:.1f} % of the profile is saturated{}.".format(top, sat, now)
        if not known:
            return {"status": "bright", "duty_percent": None, "pulse_us": None, "version": ADVICE_VERSION, "text": text + " Lower the laser pulse width on the Config page, then measure again."}
        d, w = dimmer(LEVEL_TARGET / max(top, 1.0))
        todo = change(d, w)
        text += (" Set " + todo + " on the Config page (the pulse first, to keep it short), then measure again.") if todo else " The laser pulse width is already at its minimum: lower the laser current on the Config page."
        return {"status": "bright", "duty_percent": d, "pulse_us": w, "version": ADVICE_VERSION, "text": text}
    if contrast < CONTRAST_GOOD:
        text = "dim: the pattern varies by only {:.0f} grey levels ({:.0f} or more is good){}.".format(contrast, CONTRAST_GOOD, now)
        if not known:
            return {"status": "dim", "duty_percent": None, "pulse_us": None, "version": ADVICE_VERSION, "text": text + " Raise the laser current or pulse width on the Config page, then measure again."}
        d, w = brighter(min(CONTRAST_TARGET / max(contrast, 1.0), 4.0))
        if (d, w) == (duty_percent, pulse_us):
            return {"status": "dim", "duty_percent": None, "pulse_us": None, "version": ADVICE_VERSION, "text": text + " The laser current and pulse width are already at their limits: check the target's position and the laser's aim."}
        return {"status": "dim", "duty_percent": d, "pulse_us": w, "version": ADVICE_VERSION, "text": text + " Set " + change(d, w) + " on the Config page (the current first, to keep the pulse short), then measure again."}
    text = "good: the pattern varies by {:.0f} grey levels and the brightest parts reach {:.0f} of 255; the laser settings{} suit.".format(contrast, top, now)
    d, w = None, None
    if known and duty_percent < dhi * 0.8:                  # the same light with a shorter pulse
        r = dhi / duty_percent
        d, w = dhi, pulse(pulse_us / r)
        if w < pulse_us - 1e-9:
            text += " For less blur, the same brightness comes from {} (full current, shorter pulse).".format(change(d, w))
        else:
            d = w = None
    return {"status": "good", "duty_percent": d, "pulse_us": w, "version": ADVICE_VERSION, "text": text}


class OffsetService(collimate.CollimationService):
    def __init__(self, live, defaults=None, aux=None, store=None, forget=None, current=None, fit_runner=run_fit, reports_dir=collimate.REPORTS_DIR, clock=time.time,
                 frames=collimate.FRAMES, poll_s=0.1):
        self.aux = aux or (lambda: {"path_length_mm": auxdata.DEFAULT_PATH_LENGTH})
        self.store = store or auxdata.save_offset
        self.forget = forget or auxdata.clear_offset
        self.current = current or auxdata.load_offset
        super().__init__(live, defaults, fit_runner, reports_dir, clock, frames, poll_s)

    def _clear(self):
        self.profiles = {}             # "camera" / "laser" -> the position's measurement
        self.result = None
        self._job = None

    def gap_mm(self):
        try:
            return float(self.aux().get("path_length_mm", auxdata.DEFAULT_PATH_LENGTH))
        except (TypeError, ValueError, AttributeError):
            return auxdata.DEFAULT_PATH_LENGTH

    # -- what the page asks -------------------------------------------------------------------------------------------------
    def info(self):
        try:
            preview._numpy()
            ok, reason = True, None
        except preview.PreviewUnavailable as exc:
            ok, reason = False, str(exc)
        gap = self.gap_mm()
        d = self.defaults()
        return {"available": ok, "reason": reason, "frames": self.frames, "frames_limits": list(collimate.FRAMES_LIMITS), "gap_mm": gap, "gap_ok": gap >= MIN_GAP_MM,
                "min_gap_mm": MIN_GAP_MM, "target_mm": TARGET_T_MM, "range_mm": list(RANGE_MM), "laser": self._laser_settings(), "current": self.current(), "positions": POSITIONS,
                "advice": advice_constants(), "constants": {"slit_pitch_mm": collimation.SLIT_PITCH_MM, "wavelength_nm": d["wavelength_nm"], "pixel_um": d["pixel_um"]}, "reports": self.reports()}

    def status(self):
        with self._lock:
            job = dict(self._job) if self._job else None
            profiles = {k: dict(v) for k, v in self.profiles.items()}
            result = dict(self.result) if self.result else None
        return {"job": job, "positions": profiles, "result": result, "gap_mm": self.gap_mm(), "current": self.current(), "laser": self._laser_settings(),
                "preview": self._preview_status()}

    # -- the measurements ---------------------------------------------------------------------------------------------------
    def measure(self, position, frames=None):
        """Start measuring the target on the "camera" or the "laser" window. CollimateBusy if a measurement is running; ValueError for a position that does not exist, a
        path length that is too short, or a preview that is not running."""
        if position not in POSITIONS:
            raise ValueError("the position must be camera or laser")
        if self.gap_mm() < MIN_GAP_MM:
            raise ValueError("the offset needs the 50 mm spine: set the path length on the Config page ({:g} mm is set)".format(self.gap_mm()))
        frames = self.frames if frames is None else int(frames)
        if not collimate.FRAMES_LIMITS[0] <= frames <= collimate.FRAMES_LIMITS[1]:
            raise ValueError("frames must be between {} and {}".format(*collimate.FRAMES_LIMITS))
        preview._numpy()
        with self._lock:
            if self._job and self._job["phase"] in ("starting", "capturing", "fitting"):
                raise CollimateBusy("a measurement is running")
            cid = self._pcid
            if not cid or not self._preview_running(cid):
                raise ValueError("start the live preview and check the alignment first: a measurement uses the running preview")
            self._cancel.clear()
            self._job = {"label": position, "phase": "starting", "frames": 0, "target_frames": frames, "error": None, "started": self.clock(),
                         "message": "Taking frames from the live preview"}
            self._thread = threading.Thread(target=self._run_position, args=(position, frames, cid), daemon=True, name="offset")
            self._thread.start()

    def _run_position(self, position, frames, cid):
        try:
            mean = self._capture(frames, cid)
            if self._cancel.is_set():
                raise MeasureFailed("cancelled")
            profile, step, tilt_deg, quality = self._profile(mean, "the target on the {} window, with the laser's light reaching it".format(position))
            warnings = []
            if tilt_deg is not None and abs(tilt_deg) > collimate.TILT_WARN_DEG:
                warnings.append("the pattern is rotated {:.1f} degrees about the optical axis: hold the target square to the window (the rows are sheared to correct it)".format(tilt_deg))
            laser = self._laser_settings()
            rec = {"position": position, "laser": None if not laser else {"duty_percent": laser.get("duty_percent"), "pulse_us": laser.get("pulse_us"), "gain": laser.get("gain")}, "profile": [round(float(v), 2) for v in profile], "step_mm": step, "tilt_deg": tilt_deg, "quality": quality, "frames": frames,
                   "advice": exposure_advice(quality, (laser or {}).get("pulse_us"), (laser or {}).get("duty_percent")), "warnings": warnings, "time": datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
            with self._lock:
                self.profiles[position] = rec
                self.result = None             # a new pattern invalidates the fit
                both = len(self.profiles) == 2
            if both:
                self._set_job(phase="fitting", message="Fitting both patterns together (this takes a minute or two)")
                self._fit()
            with self._lock:
                self._job = dict(self._job, phase="done", message="Done" if both else "Measured; now the target on the other window", error=None)
        except (MeasureFailed, CameraBusy) as exc:
            self._set_job(phase="error", error=str(exc), message=str(exc))
        except Exception as exc:
            self._set_job(phase="error", error="the measurement failed: {}".format(exc), message="the measurement failed: {}".format(exc))

    def _fit(self):
        d = self.defaults()
        near, far = self.profiles["camera"], self.profiles["laser"]
        if abs(near["step_mm"] - far["step_mm"]) > 1e-9:
            raise MeasureFailed("the two profiles have different pixel steps")
        path = self.gap_mm()
        gap = path - TARGET_T_MM               # the membrane's distance from the camera-window position to the laser-window position
        t0 = time.monotonic()
        fit = self.fit_runner({"near": near["profile"], "far": far["profile"], "pixel_mm": near["step_mm"], "wavelength_nm": d["wavelength_nm"],
                               "pitch_mm": collimation.SLIT_PITCH_MM, "gap_mm": gap, "range_mm": list(RANGE_MM), "step_mm": STEP_MM, "slits": 2})
        warnings = []
        if fit["at_edge"]:
            warnings.append("the best offset is at the edge of the range tried ({:g} to {:g} mm): check that the target is on the right windows and the 50 mm spine is fitted".format(*RANGE_MM))
        if fit["err_mm"] is None or fit["err_mm"] > ERR_WARN_MM:
            warnings.append("the offset is not well determined (error {}): measure again, with the target flat on the window".format(
                "unknown" if fit["err_mm"] is None else "{:.1f} mm".format(fit["err_mm"])))
        for k, name in enumerate(("camera", "laser")):
            contrast = self.profiles[name_key(k)]["quality"]["contrast"]
            if contrast > 0 and fit["rms"][k] > RMS_WARN_FRACTION * contrast:
                warnings.append("the pattern on the {} window does not match the fit well (the fit leaves {:.0f} % of the pattern's variation unexplained)".format(name, 100.0 * fit["rms"][k] / contrast))
        p0, p1 = fit["pitches_mm"]
        if abs(p0 / p1 - 1.0) * 100.0 > PITCH_WARN_PCT:
            warnings.append("the slit pitch fitted at the two windows differs by {:.1f} %: the target may have moved or tilted".format(abs(p0 / p1 - 1.0) * 100.0))
        out = dict(fit, gap_mm=gap, path_length_mm=path, target_mm=TARGET_T_MM, warnings=warnings, fit_s=round(time.monotonic() - t0, 1), wavelength_nm=d["wavelength_nm"], pixel_um=d["pixel_um"],
                   time=datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
        with self._lock:
            self.result = out

    # -- keeping the result -----------------------------------------------------------------------------------------------------
    def apply(self, note=""):
        """Save the fitted offset on the instrument (it is written into every image from the next start of sampling) and a report file; returns (record, report name).
        ValueError if there is no result."""
        with self._lock:
            res = dict(self.result) if self.result else None
            profiles = {k: dict(v) for k, v in self.profiles.items()}
        if not res:
            raise ValueError("there is no result to keep: both positions have to be measured")
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        rec = self.store(res["offset_mm"], res.get("err_mm"), now.strftime("%Y-%m-%d %H:%M:%S UTC"), res["path_length_mm"], "two-position slit fit")
        doc = {"saved": now.strftime("%Y-%m-%d %H:%M:%S UTC"), "note": str(note)[:500], "offset": rec, "result": res, "positions": profiles}
        os.makedirs(self.reports_dir, exist_ok=True)
        name = "offset_{}.json".format(now.strftime("%Y%m%d_%H%M%SZ"))
        tmp = os.path.join(self.reports_dir, name + ".new")
        with open(tmp, "w") as f:
            json.dump(doc, f, indent=1)
        os.replace(tmp, os.path.join(self.reports_dir, name))
        return rec, name

    def clear_saved(self):
        """Forget the offset saved on the instrument: images carry none again."""
        self.forget()

    def reports(self):
        try:
            return sorted((n for n in os.listdir(self.reports_dir) if n.startswith("offset_") and n.endswith(".json")), reverse=True)
        except OSError:
            return []
