# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""The laser and camera settings that sampling and the live preview share: the laser current, the laser pulse width and the camera gain.

The Config page saves them in the settings file (the one that holds the sampling-at-boot setting, which survives reboots);
acquisition.py reads them when a run is started without those options on the command line, and the live camera reads them each time it
starts, so a change applies from the next start. The exposure is not a setting: it is the camera's shortest (100 us) whenever the laser
is on, so the room light is rejected as well as it can be. A longer pulse raises the signal against room light.

Standard library only. The current is limited to what the hardware allows (60 %) and the pulse width to 1 us.
"""
import json
import os

from hardware import GAIN_MAX, LASER_MAX_DUTY_PERCENT, check_laser_timing

SETTINGS_PATH = "/var/lib/canary/settings.json"
KEY = "optics"
DEFAULTS = {"laser_duty": LASER_MAX_DUTY_PERCENT, "laser_pulse_us": 0.2, "gain": 0}
PULSE_MAX_US = 1.0   # the longest pulse the Config page allows: 1 us stays inside the eye-safety single-pulse limit with the corrected limit for long pulse trains
                     # (issue #43) and smears a particle moving at 1 m/s by under 2 um; acquisition.py can still be given a longer one by hand
LIMITS = {"laser_duty": (0.0, LASER_MAX_DUTY_PERCENT), "laser_pulse_us": (0.04, PULSE_MAX_US), "gain": (0, GAIN_MAX)}
LABELS = {"laser_duty": "laser current", "laser_pulse_us": "laser pulse width", "gain": "gain"}


def validate(values):
    """The three settings as a clean dict (pulse width rounded to the firmware's 40 ns step). ValueError for anything missing or out of range."""
    out = {}
    for key in DEFAULTS:
        if key not in values:
            raise ValueError("{} is missing".format(LABELS[key]))
        v = values[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("{} must be a number".format(LABELS[key]))
        lo, hi = LIMITS[key]
        if not lo <= v <= hi:
            raise ValueError("{} must be between {:g} and {:g}".format(LABELS[key], lo, hi))
        out[key] = float(v)
    out["gain"] = int(round(out["gain"]))
    _, out["laser_pulse_us"] = check_laser_timing(1350.0, out["laser_pulse_us"])      # the width the firmware can make: 40 ns steps
    return out


def load(path=SETTINGS_PATH):
    """What is saved, or the defaults: each setting that is missing or not valid is its default."""
    out = dict(DEFAULTS)
    try:
        with open(path) as f:
            saved = json.load(f).get(KEY, {})
        for key in DEFAULTS:
            if key in saved:
                try:
                    out[key] = validate(dict(DEFAULTS, **{key: saved[key]}))[key]
                except (ValueError, TypeError):
                    pass
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return out


def save(values, path=SETTINGS_PATH):
    """Validate and save (the other settings in the file are kept); returns what was saved."""
    clean = validate(values)
    try:
        with open(path) as f:
            settings = json.load(f)
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    settings[KEY] = clean
    tmp = path + ".new"
    with open(tmp, "w") as f:
        json.dump(settings, f)
    os.replace(tmp, path)
    return clean
