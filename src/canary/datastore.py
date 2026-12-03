"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Where the acquisition data lives and how it is listed (issue #27). Each acquisition run
is a directory of frames under one data root, /srv/canary/data, which is separate from
the canary user's home so that the read-only SFTP account can be confined to it
(src/data/install.sh). A run directory holds `frame_<UTC time>_<ms>ms_<seq>.tiff`
files and an `events.log`; only those names are ever listed or served.
"""
import os
import re
import struct
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_ROOT = "/srv/canary/data"
SFTP_USER = "canary-data"  # the read-only account confined to the data store (src/data/install.sh)
EVENTS_NAME = "events.log"
FRAME_RE = re.compile(r"^frame_(\d{8}T\d{6})_(\d{3})ms_(\d{6})\.tiff$")
RUN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
ACTIVE_RESCAN_S = 5.0  # the run being written changes constantly; rescan it at most this often


def default_output_root(home=None):
    """The data root if it exists and can be written, else ~/canary-data (a board that has not
    been provisioned with src/data/install.sh)."""
    root = Path(DATA_ROOT)
    if root.is_dir() and os.access(root, os.W_OK):
        return root
    return (Path(home) if home else Path.home()) / "canary-data"


def valid_run(name):
    return bool(RUN_RE.match(name)) and name not in (".", "..")


def valid_file(name):
    return name == EVENTS_NAME or bool(FRAME_RE.match(name))


def _iso(stamp, ms):
    t = datetime.strptime(stamp, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S") + ".{}Z".format(ms)


AUX_KEYS = ("station_id", "note")        # the text fields of auxiliary data a run's frames carry (auxdata.py), and refractive_index and path_length_mm
AUX_NUMBERS = ("refractive_index", "path_length_mm", "offset_mm")


def empty_aux():
    return dict(dict.fromkeys(AUX_KEYS, ""), **dict.fromkeys(AUX_NUMBERS))


def frame_description(path):
    """The metadata text (the TIFF's ImageDescription) of a frame file, or "" if it cannot be read. Standard library only: the
    frames are the little-endian TIFFs of acquisition.py, whose first IFD gives the description's offset."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            if len(head) < 8 or head[:4] != b"II*\x00":
                return ""
            f.seek(int.from_bytes(head[4:8], "little"))
            n = int.from_bytes(f.read(2), "little")
            for _ in range(min(n, 64)):
                tag, typ, count, value = struct.unpack("<HHII", f.read(12))
                if tag == 270 and typ == 2 and 0 < count <= 4096:
                    f.seek(value)
                    return f.read(count).rstrip(b"\x00").decode("ascii", "replace")
    except (OSError, struct.error):
        pass
    return ""


def frame_fields(path):
    """All the key=value pairs of a frame's metadata as a dict of text ({} when it has none)."""
    out = {}
    for part in frame_description(path).split(";"):
        key, sep, value = part.partition("=")
        if sep and key:
            out[key] = value
    return out


def frame_aux(path):
    """{"station_id": text, "note": text, "refractive_index": number, "path_length_mm": number, "offset_mm": number} from a frame's metadata (an empty string, or None for a
    number, for one the frame does not carry)."""
    out = empty_aux()
    for part in frame_description(path).split(";"):
        key, _, value = part.partition("=")
        if key in AUX_KEYS:
            out[key] = value
        elif key in AUX_NUMBERS:
            try:
                out[key] = float(value)
            except ValueError:
                pass
    return out


def frame_sensors(path):
    """{"pressure_dbar": number, "temperature_c": number} from a frame's metadata: the external sensors' readings at the frame (a key is left out
    when the frame has no value for it: not recorded, or NA because the sensor did not answer)."""
    out = {}
    for part in frame_description(path).split(";"):
        key, _, value = part.partition("=")
        if key in ("pressure_dbar", "temperature_c"):
            try:
                out[key] = float(value)
            except ValueError:
                pass
    return out


def scan_run(path):
    """Frame count, bytes, first and last frame time (UTC), whether there is an events.log, and the auxiliary data of the first frame."""
    frames, size, first, last, events = 0, 0, None, None, False
    first_name = None
    for entry in os.scandir(path):
        if entry.is_symlink():
            continue  # only real files are counted, never anything a link points at
        m = FRAME_RE.match(entry.name)
        if m:
            frames += 1
            size += entry.stat().st_size
            key = (m.group(1), m.group(2))
            if first is None or key < first:
                first, first_name = key, entry.name
            last = key if last is None or key > last else last
        elif entry.name == EVENTS_NAME:
            events = True
            size += entry.stat().st_size
    return {"frames": frames, "bytes": size, "events": events,
            "aux": frame_aux(os.path.join(path, first_name)) if first_name else empty_aux(),
            "first_utc": _iso(*first) if first else None, "last_utc": _iso(*last) if last else None}


def run_files(root, run, first=None, last=None):
    """Paths to download for a run, events.log first then the frames in order. `first` and `last` limit
    the frames to those sequence numbers (inclusive). Raises FileNotFoundError for an invalid or
    missing run."""
    if not valid_run(run):
        raise FileNotFoundError(run)
    base = Path(root) / run
    if base.is_symlink() or not base.is_dir():
        raise FileNotFoundError(run)
    frames = []
    events = None
    for entry in os.scandir(base):
        if entry.is_symlink():
            continue
        m = FRAME_RE.match(entry.name)
        if m:
            seq = int(m.group(3))
            if (first is None or seq >= first) and (last is None or seq <= last):
                frames.append(base / entry.name)
        elif entry.name == EVENTS_NAME and entry.is_file():
            events = base / entry.name
    frames.sort(key=lambda p: p.name)
    return ([events] if events is not None else []) + frames


def run_file(root, run, name):
    """One servable file of a run, or FileNotFoundError."""
    if not valid_run(run) or not valid_file(name):
        raise FileNotFoundError(name)
    path = Path(root) / run / name
    if path.is_symlink() or (Path(root) / run).is_symlink() or not path.is_file():
        raise FileNotFoundError(name)
    return path


class NotDataError(Exception):
    """A run directory holds something that is not acquisition data, so it is not deleted."""


def delete_run(root, run):
    """Delete a run: its frames and events log, then the directory. Nothing is deleted unless every
    entry is a regular file with an acquisition data name (symbolic links and anything else make it
    refuse: NotDataError). Returns {"frames", "bytes"}. FileNotFoundError for an invalid or missing run."""
    if not valid_run(run):
        raise FileNotFoundError(run)
    base = Path(root) / run
    if base.is_symlink() or not base.is_dir():
        raise FileNotFoundError(run)
    entries = list(os.scandir(base))
    for e in entries:
        if e.is_symlink() or not e.is_file(follow_symlinks=False) or not valid_file(e.name):
            raise NotDataError("{} holds files that are not acquisition data ({}); it was left alone".format(run, e.name))
    frames = sum(1 for e in entries if FRAME_RE.match(e.name))
    size = sum(e.stat(follow_symlinks=False).st_size for e in entries)
    for e in entries:
        os.unlink(e.path)
    os.rmdir(base)
    return {"frames": frames, "bytes": size}


def parse_date(text):
    """A date as YYYY-MM-DD, as midnight UTC. ValueError if it is anything else."""
    if not isinstance(text, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        raise ValueError("the date must be YYYY-MM-DD")
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def run_start(name, path):
    """When a run started (UTC): from its name if that is a start time (YYYYmmddTHHMMSS), else from its first frame; None if neither says."""
    try:
        m = re.match(r"^(\d{8}T\d{6})", name)
        if m:
            return datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        first = scan_run(path)["first_utc"]
        if first:
            return datetime.strptime(first[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, OSError):
        pass
    return None


def _dated_runs(root):
    """[(entry, start)] for the runs under root whose start time is known (the others are listed in the second list), in name order."""
    dated, unknown = [], []
    try:
        entries = sorted((e for e in os.scandir(root) if e.is_dir(follow_symlinks=False) and valid_run(e.name)), key=lambda e: e.name)
    except OSError:
        return dated, unknown
    for e in entries:
        start = run_start(e.name, e.path)
        (dated if start is not None else unknown).append((e, start) if start is not None else e)
    return dated, unknown


def run_dates(root):
    """The UTC dates on which runs started, oldest first: [{"date": "YYYY-MM-DD", "runs": n}]."""
    counts = {}
    for _e, start in _dated_runs(root)[0]:
        day = start.strftime("%Y-%m-%d")
        counts[day] = counts.get(day, 0) + 1
    return [{"date": d, "runs": counts[d]} for d in sorted(counts)]


def delete_runs_between(root, date_from, date_to, dry_run=False):
    """Delete every run that started from 00:00 UTC on `date_from` to the end of `date_to` (both YYYY-MM-DD, both days included); dry_run only counts them. A run whose start time cannot be
    told is left alone, and so is one that holds anything but acquisition data. Returns {"from", "to", "runs", "frames", "bytes", "left": [reasons]}. ValueError for a bad date or an end before the start."""
    start_t = parse_date(date_from)
    end_t = parse_date(date_to) + timedelta(days=1)
    if end_t <= start_t:
        raise ValueError("the end date is before the start date")
    out = {"from": date_from, "to": date_to, "runs": 0, "frames": 0, "bytes": 0, "left": []}
    dated, unknown = _dated_runs(root)
    out["left"] += ["{}: its start time is not known".format(e.name) for e in unknown]
    for e, start in dated:
        if not start_t <= start < end_t:
            continue
        try:
            if dry_run:
                s = scan_run(e.path)
                got = {"frames": s["frames"], "bytes": s["bytes"]}
            else:
                got = delete_run(root, e.name)
        except NotDataError as exc:
            out["left"].append(str(exc))
            continue
        except (FileNotFoundError, OSError) as exc:
            out["left"].append("{}: {}".format(e.name, exc))
            continue
        out["runs"] += 1
        out["frames"] += got["frames"]
        out["bytes"] += got["bytes"]
    return out


class RunIndex:
    """The runs under a data root, cached: a finished run is rescanned only when its directory
    changes, the run being written at most every ACTIVE_RESCAN_S."""

    def __init__(self, root, clock=time.monotonic):
        self.root = Path(root)
        self.clock = clock
        self._cache = {}  # name -> (key, scan)

    def runs(self, active=None):
        out = []
        try:
            entries = [e for e in os.scandir(self.root)
                       if e.is_dir(follow_symlinks=False) and valid_run(e.name)]
        except OSError:
            return out
        now = self.clock()
        for e in entries:
            mtime = e.stat().st_mtime_ns
            key = (mtime, int(now // ACTIVE_RESCAN_S)) if e.name == active else (mtime, None)
            cached = self._cache.get(e.name)
            if cached is None or cached[0] != key:
                try:
                    cached = (key, scan_run(e.path))
                except OSError:
                    continue
                self._cache[e.name] = cached
            out.append(dict(cached[1], name=e.name, active=(e.name == active)))
        for gone in set(self._cache) - {e.name for e in entries}:
            del self._cache[gone]
        out.sort(key=lambda r: r["name"], reverse=True)
        return out
