# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Auxiliary data written into every image's metadata: a station ID and a free note, set on the Config page.

They are saved in the settings file (with the laser and camera settings, optics.py) and read when a run starts (acquisition.py), so a change
applies from the next start of sampling. A field that is empty is left out of the metadata. Values are one line of printable ASCII
without a semicolon (the metadata is a list of key=value pairs separated by semicolons).

Standard library only.
"""
import json
import os

SETTINGS_PATH = "/var/lib/canary/settings.json"
KEY = "aux"
FIELDS = {"station_id": ("Station ID", 32), "note": ("Note", 80)}      # key: (label, longest value)
DEFAULTS = {key: "" for key in FIELDS}


def validate(values):
    """The two fields as a clean dict (missing ones empty, spaces at the ends removed). ValueError for a value that is too long, not a string,
    or has a character that is not printable ASCII or is a semicolon."""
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
    """The fields that are set, as metadata text with a trailing semicolon ("station_id=A1;note=test;"), or "" when none is."""
    return "".join("{}={};".format(key, values[key]) for key in FIELDS if values.get(key))
