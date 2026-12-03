"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The fit of the offset page (offset.py), run as a separate process like collimate_fit.py: it reads one request as JSON on standard input and writes the result as
JSON on standard output.

    request:  {"near": [grey levels of the pattern with the target on the camera window], "far": [the same with the target on the laser window],
               "pixel_mm": width of a profile point, "wavelength_nm": 660, "pitch_mm": the target's slit pitch (the first guess), "gap_mm": the distance between the
               windows' outer faces, "range_mm": [lowest, highest offset tried], "step_mm": 1.0}
    result:   {"ok": true, "offset_mm", "err_mm", "err_fit_mm", "err_scale_mm", "trials": [[offset, summed squared residual]], "at_edge", "pitches_mm", "rms", "noise", "chi2_per_dof",
               "curves": [the two fitted profiles at the best trial], "centres_mm": [[...], [...]], "widths_mm": [[...], [...]]}
              or {"ok": false, "error": text}

The fitting is tools/slit_fresnel.py's fit_offset(); numpy and scipy come from the system or from ~/canary-pylib.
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

    near, far = (np.asarray(req[k], dtype=float) for k in ("near", "far"))
    pixel = float(req["pixel_mm"])
    wavelength = float(req.get("wavelength_nm", 660.0)) * 1e-6
    lo, hi = (float(v) for v in req.get("range_mm", (4.0, 24.0)))
    out = sf.fit_offset(near, far, pixel, wavelength, float(req.get("pitch_mm", 2.0)), float(req["gap_mm"]), offset_range=(lo, hi),
                        step_mm=float(req.get("step_mm", 1.0)), n=int(req.get("slits", 2)))
    n = int(req.get("slits", 2))
    best = out["trial_best"]
    curves, centres, widths = [], [], []
    for k, (prof, dz) in enumerate(((near, 0.0), (far, float(req["gap_mm"])))):
        q = np.asarray(out["params"][k])
        x = np.arange(len(prof)) * pixel
        curves.append([round(float(v), 2) for v in sf.model(q, x, best + dz, wavelength, n)])
        centres.append([float(v) for v in sf.centres_of(q, n)])
        widths.append([float(v) for v in q[n:2 * n]])
    return {"ok": True, "offset_mm": out["offset_mm"], "err_mm": out["err_mm"] if out["err_mm"] == out["err_mm"] else None, "err_fit_mm": out["err_fit_mm"] if out["err_fit_mm"] == out["err_fit_mm"] else None,
            "err_scale_mm": out["err_scale_mm"], "trials": out["trials"],
            "at_edge": out["at_edge"], "pitches_mm": out["pitches_mm"], "rms": out["rms"], "noise": out["noise"], "chi2_per_dof": out["chi2_per_dof"],
            "trial_best": best, "curves": curves, "centres_mm": centres, "widths_mm": widths}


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
