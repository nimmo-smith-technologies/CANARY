# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Auxiliary data written into every image's metadata: a station ID, a free note, the refractive index of the sample medium and the path length (the
spine in use), set on the Config page.

They are saved in the settings file (with the laser and camera settings, optics.py) and read when a run starts (acquisition.py), so a change
applies from the next start of sampling. A text field that is empty is left out of the metadata. Values are one line of printable ASCII
without a semicolon (the metadata is a list of key=value pairs separated by semicolons). The refractive index (1.00 for air, 1.33 for water)
is a number between 1 and 2 that the Preview page picks up for its reconstruction. The path length is the distance between the window faces, in
millimetres (50, 25 or 12.5 for the spines, or any other value from 1 to 200); the Preview page takes it as the deepest plane to reconstruct.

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
PATH_LENGTH = "path_length_mm"
PATH_LENGTH_LIMITS = (1.0, 200.0)
DEFAULT_PATH_LENGTH = 50.0             # the standard spine
SPINES = (50.0, 25.0, 12.5)            # the printed spines' gaps, in mm
OFFSET_KEY = "offset"                  # the measured offset: {"offset_mm", "err_mm", "time", "path_length_mm", "method"}
OFFSET_LIMITS = (0.0, 100.0)
DEFAULTS = dict({key: "" for key in FIELDS}, **{REFRACTIVE_INDEX: DEFAULT_REFRACTIVE_INDEX, PATH_LENGTH: DEFAULT_PATH_LENGTH})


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
    pl = values.get(PATH_LENGTH, DEFAULT_PATH_LENGTH)
    lo, hi = PATH_LENGTH_LIMITS
    if isinstance(pl, bool) or not isinstance(pl, (int, float)):
        raise ValueError("path length must be a number")
    if not lo <= pl <= hi:
        raise ValueError("path length must be between {:g} and {:g} mm".format(lo, hi))
    out[PATH_LENGTH] = round(float(pl), 2)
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
        for key, default in ((REFRACTIVE_INDEX, DEFAULT_REFRACTIVE_INDEX), (PATH_LENGTH, DEFAULT_PATH_LENGTH)):
            try:
                out[key] = validate({key: saved.get(key, default)})[key]
            except (ValueError, TypeError, AttributeError):
                pass
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    out["offset_mm"] = (load_offset(path) or {}).get("offset_mm")
    return out


def load_offset(path=SETTINGS_PATH):
    """The saved offset record ({"offset_mm", "err_mm", "time", ...}) or None when there is none or it is not valid."""
    try:
        with open(path) as f:
            rec = json.load(f).get(OFFSET_KEY)
        v = rec["offset_mm"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not OFFSET_LIMITS[0] <= v <= OFFSET_LIMITS[1]:
            return None
        return dict(rec)
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None


def save_offset(offset_mm, err_mm=None, time=None, path_length_mm=None, method="", path=SETTINGS_PATH):
    """Save the measured offset (the other settings in the file are kept); returns the record. ValueError for a value outside 0 to 100 mm or not a number."""
    if isinstance(offset_mm, bool) or not isinstance(offset_mm, (int, float)) or not OFFSET_LIMITS[0] <= offset_mm <= OFFSET_LIMITS[1]:
        raise ValueError("offset must be a number between {:g} and {:g} mm".format(*OFFSET_LIMITS))
    rec = {"offset_mm": round(float(offset_mm), 2), "err_mm": None if err_mm is None else round(float(err_mm), 2), "time": time,
           "path_length_mm": path_length_mm, "method": str(method)[:80]}
    try:
        with open(path) as f:
            settings = json.load(f)
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    settings[OFFSET_KEY] = rec
    tmp = path + ".new"
    with open(tmp, "w") as f:
        json.dump(settings, f)
    os.replace(tmp, path)
    return rec


def clear_offset(path=SETTINGS_PATH):
    """Forget the saved offset."""
    try:
        with open(path) as f:
            settings = json.load(f)
        if isinstance(settings, dict) and settings.pop(OFFSET_KEY, None) is not None:
            tmp = path + ".new"
            with open(tmp, "w") as f:
                json.dump(settings, f)
            os.replace(tmp, path)
    except (OSError, ValueError):
        pass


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
    """The fields that are set, as metadata text with a trailing semicolon ("refractive_index=1.33;path_length_mm=50;offset_mm=12.4;station_id=A1;note=test;"), or "" when none is."""
    n, pl, off = values.get(REFRACTIVE_INDEX), values.get(PATH_LENGTH), values.get("offset_mm")
    return ("refractive_index={:g};".format(n) if n is not None else "") + ("path_length_mm={:g};".format(pl) if pl is not None else "") + (
        "offset_mm={:g};".format(off) if off is not None else "") + "".join(
        "{}={};".format(key, values[key]) for key in FIELDS if values.get(key))
