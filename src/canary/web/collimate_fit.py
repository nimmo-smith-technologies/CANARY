"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The fit of the collimation page (collimate.py), run as a separate process so that the web interface and the camera keep their share of the processor
(the fit takes tens of seconds on the board and would otherwise hold the interpreter): it reads one request as JSON on standard input and writes the
result as JSON on standard output.

    request:  {"profile": [grey levels], "z_mm": distance of the target from the sensor, "pixel_mm": width of a profile point,
               "wavelength_nm": 660, "pitch_mm": the target's slit pitch (the first guess), "slits": 2}
    result:   {"ok": true, "pitch_mm", "pitch_err_mm", "centres_mm", "widths_mm", "blur_mm", "rms", "noise", "curve": [the fitted profile],
               "at_limit": whether the pitch ended at the edge of what the fit allows}
              or {"ok": false, "error": text}

The fitting is tools/slit_fresnel.py's (a Fresnel diffraction model of the slits); numpy and scipy come from the system or from ~/canary-pylib.
"""
import json
import os
import sys
from pathlib import Path

EXTRA_LIB = Path.home() / "canary-pylib"
TOOLS = Path(__file__).resolve().parent.parent / "tools"


def fit(req):
    if EXTRA_LIB.is_dir() and str(EXTRA_LIB) not in sys.path:
        sys.path.append(str(EXTRA_LIB))
    sys.path.insert(0, str(TOOLS))
    import numpy as np
    import slit_fresnel as sf

    n = int(req.get("slits", 2))
    profile = np.asarray(req["profile"], dtype=float)
    z, pixel = float(req["z_mm"]), float(req["pixel_mm"])
    wavelength = float(req.get("wavelength_nm", 660.0)) * 1e-6
    guess = float(req.get("pitch_mm", 2.0))
    q, err, rms = sf.fit_profile(profile, z, pixel, wavelength, pitch_guess=guess, n=n)
    x = np.arange(len(profile)) * pixel
    lo, hi = sf.pitch_limits(guess)
    pitch = float(q[1])
    return {"ok": True, "pitch_mm": pitch, "pitch_err_mm": float(err[1]) if err[1] == err[1] else None,
            "centres_mm": [float(v) for v in sf.centres_of(q, n)], "widths_mm": [float(v) for v in q[n:2 * n]], "blur_mm": float(q[2 * n + 3]),
            "rms": float(rms), "noise": sf.noise_floor(profile), "curve": [round(float(v), 2) for v in sf.model(q, x, z, wavelength, n)],
            "at_limit": bool(pitch < lo + 1e-3 or pitch > hi - 1e-3)}


def main():
    try:
        os.nice(10)
    except OSError:
        pass
    try:
        out = fit(json.load(sys.stdin))
    except Exception as exc:        # the caller shows the message
        out = {"ok": False, "error": "{}: {}".format(exc.__class__.__name__, exc)}
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
