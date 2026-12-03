"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The instrument's service for the reconstruction preview (issue #40): it picks the source image (a recorded run, the latest
capture or the live camera), keeps a few recent frames in memory, answers the page's requests one at a time and drops
everything after IDLE_S without a request. The reconstruction itself (angular spectrum, contrast, the settings checks) is in
reconstruct.py, which has no instrument imports and is shared with the CANARY-explorer repository.

numpy and scipy are not part of the board's image, so they are imported only when the preview is first used, from the
system or from EXTRA_LIB (see src/README.md); without them the rest of the web interface is unaffected and the preview
says why it is not available.

The request is stateless: the source image, the reconstruction settings and the display settings all arrive with it.
"""
import collections
import os
import threading
import time
from pathlib import Path

import datastore
from camera_lock import CameraBusy
from hardware import HEIGHT, WIDTH
from web import png, reconstruct
from web.reconstruct import DEFAULTS, LIMITS, PreviewUnavailable, _int, _numpy, available, parse, read_tiff_gray8  # noqa: F401  (the other modules reach these through preview)

# Where numpy and scipy are unpacked on a board that does not have them installed (src/scripts/install-preview-deps.sh).
EXTRA_LIB = Path.home() / "canary-pylib"
reconstruct.EXTRA_LIB = EXTRA_LIB

IDLE_S = 180.0
FRAME_CACHE = 3
NAME_CACHE = 2     # sorted frame lists kept
BG_CACHE = 3       # backgrounds kept (one is 3.7 MB)
BG_FRAME_CACHE = 24    # frames kept for backgrounds (one is 0.9 MB)
BG_COMPARED = ("exposure_us", "gain", "laser_duty_pct", "laser_pulse_us", "laser_offset_us", "pixel_um")   # settings that should agree between a background and the frame it corrects


class PreviewBusy(CameraBusy):
    """The camera is in use, so the processor is left to the acquisition."""


class Superseded(Exception):
    """A newer request from the same page arrived before this one started."""


class PreviewService:
    def __init__(self, app, defaults=None, idle_s=IDLE_S, fft_workers=4):
        self.app = app
        self.defaults = dict(DEFAULTS, **(defaults or {}))
        self.idle_s = idle_s
        self.fft_workers = fft_workers
        self._lock = threading.Lock()          # one reconstruction at a time
        self._seq_lock = threading.Lock()
        self._newest = collections.OrderedDict()   # newest request number seen per page
        self._frames = collections.OrderedDict()
        self._renderer = reconstruct.PlaneRenderer(fft_workers)
        self._names = collections.OrderedDict()
        self._bgs = collections.OrderedDict()
        self._bgframes = collections.OrderedDict()
        self._timer = None

    # -- what the page asks first -------------------------------------------------------------------------------
    def info(self, cid=None):
        ok, reason = True, None
        try:
            _numpy()
        except PreviewUnavailable as exc:
            ok, reason = False, str(exc)
        latest = self.app.latest()
        live = getattr(self.app, "live", None)
        return {"available": ok, "reason": reason, "defaults": self.defaults,
                "frame": {"width": WIDTH, "height": HEIGHT}, "busy": self.app.acquiring(),
                "capture": (latest.meta if latest is not None and getattr(latest, "pixels", None) else None),
                "aux": self.app.aux_settings() if hasattr(self.app, "aux_settings") else None,     # saved image information (the refractive index for the live camera)
                "live": live.status(cid) if live is not None else None}

    def frame_info(self, run, index=None):
        """Number of frames in a run, and the name of frame `index` (0-based) if given."""
        names = self._frame_names(run)
        out = {"run": run, "count": len(names)}
        if index is not None:
            i = int(index)
            if not 0 <= i < len(names):
                raise ValueError("frame {} is not in {} ({} frames)".format(i, run, len(names)))
            out.update(index=i, name=names[i])
        return out

    # -- sources ------------------------------------------------------------------------------------------------
    def _frame_names(self, run):
        if not datastore.valid_run(run):
            raise FileNotFoundError(run)
        base = Path(self.app.data_root) / run
        if base.is_symlink() or not base.is_dir():
            raise FileNotFoundError(run)
        mtime = base.stat().st_mtime_ns
        hit = self._names.get(run)
        if hit and hit[0] == mtime:
            self._names.move_to_end(run)
            return hit[1]
        names = sorted(e.name for e in os.scandir(base) if datastore.FRAME_RE.match(e.name) and not e.is_symlink())
        self._names[run] = (mtime, names)
        while len(self._names) > NAME_CACHE:
            self._names.popitem(last=False)
        return names

    def _source(self, q):
        """(source id, display name, frame, background) for the request; the background is (mean image, frames) or None."""
        np, _ = _numpy()
        if q.get("src") == "live":
            fid, frame, taken = self.app.live.frame()
            if frame is None:
                raise FileNotFoundError("the live camera has not delivered a frame yet")
            return ("live:{}".format(fid), "live_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(taken)), frame,
                    self.app.live.background.mean())
        if q.get("src") == "run":
            run = q.get("run", "")
            names = self._frame_names(run)
            try:
                name = names[_int(q, "index", 0, 0, len(names) - 1 if names else 0)]
            except IndexError:
                raise FileNotFoundError("{} has no frames".format(run)) from None
            sid = "run:{}/{}".format(run, name)
            if sid not in self._frames:
                self._frames[sid] = read_tiff_gray8(datastore.run_file(self.app.data_root, run, name), WIDTH, HEIGHT)
            frame, stem = self._frames[sid], name[:-len(".tiff")]
        else:
            cap = self.app.latest()
            pixels = getattr(cap, "pixels", None) if cap is not None else None
            if not pixels:
                raise FileNotFoundError("no image has been captured yet")
            sid = "capture:{!r}".format(cap.meta.get("captured_unix"))
            if sid not in self._frames:
                self._frames[sid] = np.frombuffer(pixels, np.uint8).reshape(HEIGHT, WIDTH)
            frame, stem = self._frames[sid], "capture_" + str(cap.meta.get("captured_utc", "")).replace("-", "").replace(":", "")
        self._frames.move_to_end(sid)
        while len(self._frames) > FRAME_CACHE:
            self._frames.popitem(last=False)
        return sid, stem, frame, None

    def _sensors(self, q):
        """The external pressure and temperature recorded with a stored frame ({} for another source, or when the frame has none)."""
        if q.get("src") != "run":
            return {}
        run = q.get("run", "")
        names = self._frame_names(run)
        if not names:
            return {}
        name = names[_int(q, "index", 0, 0, len(names) - 1)]
        return datastore.frame_sensors(datastore.run_file(self.app.data_root, run, name))

    def _target_fields(self, q):
        """The metadata of the stored frame being shown ({} for another source)."""
        if q.get("src") != "run":
            return {}
        run = q.get("run", "")
        names = self._frame_names(run)
        if not names:
            return {}
        return datastore.frame_fields(datastore.run_file(self.app.data_root, run, names[_int(q, "index", 0, 0, len(names) - 1)]))

    def _frame_pixels(self, run, name):
        """A frame of the run for a background (a few kept, so that the local background of the next frame reuses most of these)."""
        key = (run, name)
        frame = self._bgframes.get(key)
        if frame is None:
            frame = read_tiff_gray8(datastore.run_file(self.app.data_root, run, name), WIDTH, HEIGHT)
            self._bgframes[key] = frame
            while len(self._bgframes) > BG_FRAME_CACHE:
                self._bgframes.popitem(last=False)
        else:
            self._bgframes.move_to_end(key)
        return frame

    def _background(self, q, p):
        """((mean image, frames, identifier) or None, details) for the background of the stored frame asked for, made from frames of its own run:
        "fixed" is p["bgn"] frames spread evenly over the run, "local" the p["bgn"] frames nearest the frame (as many before as after it, itself left
        out). The details have a line of text for the page and any warnings: settings that differ between the frames used or from the frame shown, a
        saturated background. FileNotFoundError for a run that is not there."""
        np, _ = _numpy()
        run = q.get("run", "")
        names = self._frame_names(run)
        if not names:
            raise FileNotFoundError("{} has no frames".format(run))
        index = _int(q, "index", 0, 0, len(names) - 1)
        local = p["bgmode"] == "local"
        picked = reconstruct.nearest_indices(len(names), index, p["bgn"]) if local else reconstruct.spread_indices(len(names), p["bgn"])
        key = (run, p["bgmode"], index if local else None, p["bgn"], p["bgstat"], len(names), names[-1])
        hit = self._bgs.get(key)
        if hit is None:
            frames, seen = [], {k: set() for k in BG_COMPARED}
            for i in picked:
                try:
                    frames.append(self._frame_pixels(run, names[i]))
                except (OSError, ValueError):
                    continue                                   # a frame that cannot be read is left out
                fields = datastore.frame_fields(datastore.run_file(self.app.data_root, run, names[i]))
                for k in BG_COMPARED:
                    if k in fields:
                        seen[k].add(fields[k])
            if len(frames) < 2:
                hit = (None, {"frames": len(frames), "meta": {}})
            else:
                image, det = reconstruct.background_from_frames(np, frames, p["bgstat"])
                det.update(meta={k: sorted(v) for k, v in seen.items() if v})
                hit = ((image, det["frames"], "{}:{}:{}:{}:{}".format(*key[:5])), det)
            self._bgs[key] = hit
            while len(self._bgs) > BG_CACHE:
                self._bgs.popitem(last=False)
        else:
            self._bgs.move_to_end(key)
        bg, det = hit
        det, warn = dict(det), []
        if bg is None:
            det["text"] = "no background: {} has fewer than two other readable frames".format(run) if local else "no background: {} has fewer than two readable frames".format(run)
        else:
            det["text"] = "{}, {} {}, {}, mean level {:.1f}".format(
                "local" if local else "fixed", det["frames"], "nearest frames" if local else "frames spread over the run", det["stat"], det["level"])
            target = self._target_fields(q)
            for k, values in det["meta"].items():
                if len(values) > 1:
                    warn.append("{} differs between the background's frames ({})".format(k, ", ".join(values)))
                elif k in target and target[k] != values[0]:
                    warn.append("{} is {} in the background and {} in this frame".format(k, values[0], target[k]))
            if det["saturated_pct"] > 1.0:
                warn.append("{:.1f} % of the background is saturated".format(det["saturated_pct"]))
        det["warn"] = warn
        return bg, det

    # -- the request --------------------------------------------------------------------------------------------
    def render(self, q):
        """(PNG bytes, details) for a plane request (query parameters as a dict of strings). PreviewUnavailable,
        PreviewBusy, Superseded, FileNotFoundError or ValueError."""
        np, _ = _numpy()
        cid = q.get("cid", "")
        if q.get("src") == "live":
            live = self.app.live
            if not live.is_owner(cid):
                from web.live import LiveBusy
                raise LiveBusy("the live camera is not yours")
            live.touch(cid)
        else:
            busy = self.app.acquiring()
            if busy:
                raise PreviewBusy("the preview is not available while the camera is in use by {}".format(busy))
        p = parse(q, WIDTH, HEIGHT)
        seq = _int(q, "seq", 0, 0, 2 ** 62)
        with self._seq_lock:
            self._newest[cid] = max(self._newest.get(cid, 0), seq)
            self._newest.move_to_end(cid)
            while len(self._newest) > 64:
                self._newest.popitem(last=False)
        with self._lock:
            if seq < self._newest.get(cid, 0):
                raise Superseded()
            self._arm()
            return self._render(np, q, p)

    def _render(self, np, q, p):
        t0 = time.perf_counter()
        sid, name, frame, bg = self._source(q)
        bginfo = None
        if q.get("src") == "run" and p["bgmode"] != "none" and p["bg"]:    # a stored frame's background is made from its own run (the live camera has its own)
            bg, bginfo = self._background(q, p)
        sensors = self._sensors(q)
        loaded = time.perf_counter() - t0
        rows, width, height, desc, d = self._renderer.render(sid, name, frame, bg, p)
        t1 = time.perf_counter()
        out = png.encode_raw(width, height, rows, desc, 1)
        d["recon"] += loaded                                  # reading the frame counts with the reconstruction
        d["png"] = d.pop("rows") + time.perf_counter() - t1
        d["frame"] = int(sid.split(":")[1]) if sid.startswith("live:") else 0
        d["sensors"] = sensors
        d["background"] = bginfo
        return out, d

    # -- memory ---------------------------------------------------------------------------------------------------
    def _arm(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self.idle_s, self.release)
        self._timer.daemon = True
        self._timer.start()

    def release(self):
        """Drop the frames, transformed holograms and planes."""
        with self._lock:
            for cache in (self._frames, self._names, self._bgs, self._bgframes):
                cache.clear()
            self._renderer.clear()
