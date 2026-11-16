# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Auxiliary data written into every image's metadata: a station ID, a free note and the refractive index of the sample medium, set on the Config page.

They are saved in the settings file (with the laser and camera settings, optics.py) and read when a run starts (acquisition.py), so a change
applies from the next start of sampling. A text field that is empty is left out of the metadata. Values are one line of printable ASCII
without a semicolon (the metadata is a list of key=value pairs separated by semicolons). The refractive index (1.00 for air, 1.33 for water)
is a number between 1 and 2 that the Preview page picks up for its reconstruction.

Standard library only.
"""
import json
import os

SETTINGS_PATH = "/var/lib/canary/settings.json"
KEY = "aux"
FIELDS = {"station_id": ("Station ID", 32), "note": ("Note", 80)}      # key: (label, longest value)
REFRACTIVE_INDEX = "refractive_index"
REFRACTIVE_INDEX_LIMITS = (1.0, 2.0)
DEFAULT_REFRACTIVE_INDEX = 1.33        # water
DEFAULTS = dict({key: "" for key in FIELDS}, **{REFRACTIVE_INDEX: DEFAULT_REFRACTIVE_INDEX})


def validate(values):
    """The fields as a clean dict (a missing text field empty, a missing refractive index the default, spaces at the ends removed). ValueError for a
    value that is too long, not a string, or has a character that is not printable ASCII or is a semicolon, or an index outside 1 to 2."""
    out = {}
    for key, (label, longest) in FIELDS.items():
        v = values.get(key, "")
        if v is None:
            v = ""
        if not isinstance(v, str):
            raise ValueError("{} must be text".format(label.lower()))
        v = v.strip()
        if len(v) > longest:
            raise ValueError("{} can be at most {} characters".format(label.lower(), longest))
        if any(not 0x20 <= ord(c) <= 0x7e or c == ";" for c in v):
            raise ValueError("{} must use printable ASCII characters and no semicolon".format(label.lower()))
        out[key] = v
    n = values.get(REFRACTIVE_INDEX, DEFAULT_REFRACTIVE_INDEX)
    lo, hi = REFRACTIVE_INDEX_LIMITS
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise ValueError("refractive index must be a number")
    if not lo <= n <= hi:
        raise ValueError("refractive index must be between {:g} and {:g}".format(lo, hi))
    out[REFRACTIVE_INDEX] = round(float(n), 4)
    return out


def load(path=SETTINGS_PATH):
    """What is saved, or empty fields; a saved field that is not valid is empty."""
    out = dict(DEFAULTS)
    try:
        with open(path) as f:
            saved = json.load(f).get(KEY, {})
        for key in FIELDS:
            try:
                out[key] = validate({key: saved.get(key, "")})[key]
            except (ValueError, TypeError, AttributeError):
                pass
        try:
            out[REFRACTIVE_INDEX] = validate({REFRACTIVE_INDEX: saved.get(REFRACTIVE_INDEX, DEFAULT_REFRACTIVE_INDEX)})[REFRACTIVE_INDEX]
        except (ValueError, TypeError, AttributeError):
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


def metadata(values):
    """The fields that are set, as metadata text with a trailing semicolon ("refractive_index=1.33;station_id=A1;note=test;"), or "" when none is."""
    n = values.get(REFRACTIVE_INDEX)
    return ("refractive_index={:g};".format(n) if n is not None else "") + "".join(
        "{}={};".format(key, values[key]) for key in FIELDS if values.get(key))
