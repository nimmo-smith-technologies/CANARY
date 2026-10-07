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
import time
from datetime import datetime, timezone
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


def scan_run(path):
    """Frame count, bytes, first and last frame time (UTC) and whether there is an events.log."""
    frames, size, first, last, events = 0, 0, None, None, False
    for entry in os.scandir(path):
        if entry.is_symlink():
            continue  # only real files are counted, never anything a link points at
        m = FRAME_RE.match(entry.name)
        if m:
            frames += 1
            size += entry.stat().st_size
            key = (m.group(1), m.group(2))
            first = key if first is None or key < first else first
            last = key if last is None or key > last else last
        elif entry.name == EVENTS_NAME:
            events = True
            size += entry.stat().st_size
    return {"frames": frames, "bytes": size, "events": events,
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
