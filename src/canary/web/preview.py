"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The reconstruction preview (issue #40): one hologram, reconstructed one plane at a time on request,
for checking the optical path and looking through recorded data before it is downloaded. It is a
preview, not a measurement: standardised processing stays in PyOPIA.

A plane is the angular-spectrum propagation of the hologram to depth z, shown as the squared real
part of the field (what PyOPIA's default holographic reconstruction gives). For a real hologram
Re(ifft2(F exp(-j phi))) = ifft2(F cos phi), so a plane costs one real kernel, one half-spectrum
product and one inverse real FFT, in float32; rows j and H-j of the half spectrum share a kernel row,
so only rows 0..H/2 are computed. The kernel is computed from the plane's own z, so any z is as cheap
as any other and the step is up to the user. The values are relative (the hologram is divided by its
own mean brightness first), not a calibrated intensity.

numpy and scipy are not part of the board's image, so they are imported only when the preview is
first used, from the system or from EXTRA_LIB (see src/README.md); without them the rest of the web
interface is unaffected and the preview says why it is not available.

The request is stateless: the source image, the reconstruction settings and the display settings
all arrive with it. The server keeps a few recent frames, plans (the transformed hologram) and planes
in memory and drops them after IDLE_S without a request.
"""
import collections
import math
import os
import struct
import sys
import threading
import time
from pathlib import Path

import datastore
from camera_lock import CameraBusy
from hardware import HEIGHT, WIDTH
from web import png

# Where numpy and scipy are unpacked on a board that does not have them installed (src/scripts/install-preview-deps.sh).
EXTRA_LIB = Path.home() / "canary-pylib"

# Reconstruction settings shown in the page. The pixel size is the OV9281's; the wavelength is the laser's as drawn in
# docs/diagrams/power-usb-architecture.drawio; the refractive index is that of water. The offset (air-equivalent
# distance from the sensor to the front of the sample volume) is NOT known yet: 0 is a placeholder until it is
# measured or taken from the housing, and it can be set in the page.
DEFAULTS = {"pixel_um": 3.0, "wavelength_nm": 660.0, "n": 1.33, "offset_mm": 0.0,
            "zmin": 0.0, "zmax": 50.0, "zstep": 0.5}
LIMITS = {"pixel_um": (0.5, 50.0), "wavelength_nm": (200.0, 1500.0), "n": (1.0, 2.0), "offset_mm": (0.0, 1000.0),
          "z": (-1000.0, 2000.0), "clip": (0.0, 20.0), "gamma": (0.1, 5.0)}
IDLE_S = 180.0
PLANE_CACHE = 6    # planes kept
PLAN_CACHE = 4     # transformed holograms kept (full size and half size)
FRAME_CACHE = 3
NAME_CACHE = 2     # sorted frame lists kept
SATURATED_LEVEL = 224   # a raw level at or above this is saturated (the camera clips at about 225)
LUT_BITS = 4095    # levels between the contrast limits before the 8-bit curve (avoids banding in the dim end)


class PreviewUnavailable(Exception):
    """numpy or scipy cannot be imported."""


class PreviewBusy(CameraBusy):
    """The camera is in use, so the processor is left to the acquisition."""


class Superseded(Exception):
    """A newer request from the same page arrived before this one started."""


_NP = None


def _numpy():
    """(numpy, scipy.fft), imported on first use."""
    global _NP
    if _NP is None:
        if EXTRA_LIB.is_dir() and str(EXTRA_LIB) not in sys.path:
            sys.path.append(str(EXTRA_LIB))
        try:
            import numpy
            import scipy.fft
        except ImportError as exc:
            raise PreviewUnavailable("the preview needs numpy and scipy ({})".format(exc)) from exc
        _NP = (numpy, scipy.fft)
    return _NP


def available():
    try:
        _numpy()
        return True
    except PreviewUnavailable:
        return False


def read_tiff_gray8(path):
    """The pixels of a CANARY frame (uncompressed 8-bit grayscale TIFF, WIDTH x HEIGHT) as a 2-D uint8 array.
    ValueError if the file is anything else."""
    np, _ = _numpy()
    with open(path, "rb") as f:
        head = f.read(8)
        if len(head) != 8 or head[:2] != b"II" or struct.unpack("<H", head[2:4])[0] != 42:
            raise ValueError("not a CANARY frame (TIFF header)")
        ifd = struct.unpack("<I", head[4:8])[0]
        f.seek(ifd)
        count = struct.unpack("<H", f.read(2))[0]
        tags = {}
        for _ in range(count):
            tag, typ, n, val = struct.unpack("<HHII", f.read(12))
            tags[tag] = val
        if (tags.get(256), tags.get(257), tags.get(258) & 0xFFFF, tags.get(259) & 0xFFFF, tags.get(277) & 0xFFFF) != \
                (WIDTH, HEIGHT, 8, 1, 1):
            raise ValueError("not a CANARY frame ({}x{}, 8-bit, uncompressed, one sample expected)".format(WIDTH, HEIGHT))
        f.seek(tags[273])
        data = f.read(WIDTH * HEIGHT)
    if len(data) != WIDTH * HEIGHT:
        raise ValueError("the frame is truncated")
    return np.frombuffer(data, np.uint8).reshape(HEIGHT, WIDTH)


class Plan:
    """The transformed hologram and the phase arrays for one set of settings; plane(z) is then one cosine,
    one product and one inverse FFT."""

    def __init__(self, frame, pixel_um, wavelength_nm, n, offset_mm, fft_workers=4):
        np, fft = _numpy()
        h, w = frame.shape
        if h % 2 or w % 2:
            raise ValueError("the frame must have even sides")
        im = frame.astype(np.float64)
        mean = im.mean()
        if not mean > 0:
            raise ValueError("the frame is black")
        im /= mean
        self.shape = (h, w)
        self.workers = fft_workers
        x = (np.arange(w) - w / 2) / (w / 2)
        y = ((np.arange(h) - h / 2) / (h / 2)).reshape(h, 1)
        f2 = fft.ifftshift(((np.pi / (pixel_um / 1e6)) ** 2) * (x[None, :] ** 2 + y ** 2))[: h // 2 + 1, : w // 2 + 1]
        two_k = 2 * (2 * np.pi / (wavelength_nm * 1e-9))
        self.p0 = f2 * (offset_mm * 1e-3) / two_k          # phase at z = 0
        self.dp = f2 * (1e-3 / n) / two_k                   # phase per mm of depth
        spectrum = fft.rfft2(im, workers=fft_workers).astype(np.complex64)
        spectrum[:, 0] = 0                                   # PyOPIA's forward filter 2: zero first row and column
        spectrum[0, :] = 0
        self.spectrum = spectrum

    def plane(self, z_mm):
        """The squared real part of the field at depth z (mm), float32, shape (H, W)."""
        np, fft = _numpy()
        h, w = self.shape
        half = h // 2
        # the angle is reduced in float64 and the cosine taken in float32
        c = np.cos(np.remainder(self.p0 + z_mm * self.dp, 2 * np.pi).astype(np.float32))
        out = np.empty_like(self.spectrum)
        np.multiply(self.spectrum[: half + 1], c, out=out[: half + 1])
        np.multiply(self.spectrum[half + 1:], c[half - 1:0:-1], out=out[half + 1:])
        field = fft.irfft2(out, s=(h, w), workers=self.workers)
        return np.square(field, out=field)


_LUTS = {}


def curve(gamma, invert):
    """12-bit to 8-bit table: 255 * t**gamma with t = i / LUT_BITS, optionally inverted (dark on light)."""
    np, _ = _numpy()
    key = (round(gamma, 3), invert)
    if key not in _LUTS:
        v = np.round(255.0 * (np.arange(LUT_BITS + 1) / LUT_BITS) ** gamma)
        _LUTS[key] = (255 - v if invert else v).astype(np.uint8)
    return _LUTS[key]


def _num(q, key, default, lo, hi):
    try:
        v = float(q.get(key, default))
    except (TypeError, ValueError):
        raise ValueError("{} must be a number".format(key)) from None
    if not (math.isfinite(v) and lo <= v <= hi):
        raise ValueError("{} must be between {:g} and {:g}".format(key, lo, hi))
    return v


def _int(q, key, default, lo, hi):
    try:
        v = int(q.get(key, default))
    except (TypeError, ValueError):
        raise ValueError("{} must be a whole number".format(key)) from None
    if not lo <= v <= hi:
        raise ValueError("{} must be between {} and {}".format(key, lo, hi))
    return v


def parse(q):
    """A request's settings, checked. ValueError (with a message for the page) for anything out of range."""
    p = {k: _num(q, k, DEFAULTS[k], *LIMITS[k]) for k in ("pixel_um", "wavelength_nm", "n", "offset_mm")}
    p["z"] = _num(q, "z", 0.0, *LIMITS["z"])
    p["proc"] = 2 if q.get("proc") == "2" else 1
    p["x"], p["y"] = _int(q, "x", 0, 0, 100000), _int(q, "y", 0, 0, 100000)
    p["w"], p["h"] = _int(q, "w", WIDTH, 1, 100000), _int(q, "h", HEIGHT, 1, 100000)
    p["ds"] = _int(q, "ds", 1, 1, 64)
    p["clip"] = _num(q, "clip", 0.5, *LIMITS["clip"])
    p["gamma"] = _num(q, "gamma", 1.0, *LIMITS["gamma"])
    p["invert"] = q.get("inv", "0") == "1"
    p["view"] = q.get("view", "preview")
    if p["view"] not in ("raw", "corrected", "preview"):
        raise ValueError("view must be raw, corrected or preview")
    p["bg"] = q.get("bg", "1") == "1"      # reconstruct from the background-corrected frame when there is a background
    p["bgop"] = q.get("bgop", "sub")       # sub: frame - background, div: frame / background
    if p["bgop"] not in ("sub", "div"):
        raise ValueError("bgop must be sub or div")
    p["static"] = q.get("mode") == "static"
    if p["static"]:
        p["lo"], p["hi"] = _num(q, "lo", 0, -1e30, 1e30), _num(q, "hi", 0, -1e30, 1e30)
    return p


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
        self._plans = collections.OrderedDict()
        self._planes = collections.OrderedDict()
        self._names = collections.OrderedDict()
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
                self._frames[sid] = read_tiff_gray8(datastore.run_file(self.app.data_root, run, name))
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

    @staticmethod
    def _corrected(np, frame, background, op, keep_mean=False):
        """The frame with the background removed (float32): divided by it, or subtracted from it. For a reconstruction the
        subtracted image keeps the background's mean level, so the image still has a positive mean to normalise by."""
        if op == "div":
            return frame / np.maximum(background, np.float32(1.0))
        out = frame - background
        return out + np.float32(background.mean()) if keep_mean else out

    def _plan(self, sid, frame, p):
        np, _ = _numpy()
        key = (sid, p["pixel_um"], p["wavelength_nm"], p["n"], p["offset_mm"], p["proc"])
        plan = self._plans.get(key)
        if plan is None:
            if p["proc"] == 2:                  # the hologram binned 2 x 2 before processing: about 4 x less work
                h, w = frame.shape
                frame = frame.astype(np.float64).reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))
            plan = Plan(frame, p["pixel_um"] * p["proc"], p["wavelength_nm"], p["n"], p["offset_mm"], self.fft_workers)
            self._plans[key] = plan
            while len(self._plans) > PLAN_CACHE:
                self._plans.popitem(last=False)
        else:
            self._plans.move_to_end(key)
        return key, plan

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
        p = parse(q)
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
        view, hit = p["view"], False
        if view == "preview":
            image, tag = frame, ""
            if bg is not None and p["bg"]:
                image, tag = self._corrected(np, frame, bg[0], p["bgop"], keep_mean=True), "|bg{}{}".format(p["bgop"], bg[1])
            key, plan = self._plan(sid + tag, image, p)
            pkey = (key, round(p["z"], 5))
            hit = pkey in self._planes
            plane = self._planes[pkey] if hit else plan.plane(p["z"])
            self._planes[pkey] = plane
            self._planes.move_to_end(pkey)
            while len(self._planes) > PLANE_CACHE:
                self._planes.popitem(last=False)
            proc, shape = p["proc"], plan.shape
        else:
            proc, shape = 1, frame.shape
            if view == "corrected":
                if bg is None:
                    raise ValueError("no background has been recorded yet")
                plane = self._corrected(np, frame, bg[0], p["bgop"])
            else:
                plane = frame
        t1 = time.perf_counter()
        ds = max(1, p["ds"] // proc)
        hp, wp = shape
        x, y = min(p["x"] // proc, wp - 1), min(p["y"] // proc, hp - 1)    # the region is in full-size pixels
        w = max(ds, min(p["w"] // proc, wp - x))
        h = max(ds, min(p["h"] // proc, hp - y))
        w -= w % ds
        h -= h % ds
        crop = plane[y:y + h, x:x + w]
        top = crop                                                           # the largest value in each output pixel (for the raw view's saturation mark)
        if ds > 1:                                                           # block mean as a sum of strided views
            acc = np.zeros((h // ds, w // ds), np.float32)
            top = np.zeros((h // ds, w // ds), np.float32) if view == "raw" else None
            for dy in range(ds):
                for dx in range(ds):
                    acc += crop[dy::ds, dx::ds]
                    if top is not None:
                        np.maximum(top, crop[dy::ds, dx::ds], out=top)
            acc *= np.float32(1.0 / (ds * ds))
            crop = acc
        if view == "raw":                                   # the camera's own 8-bit values, no contrast or curve
            lo, hi, gamma, invert = 0.0, 255.0, 1.0, False
            pixels = np.clip(np.rint(crop), 0, 255).astype(np.uint8)
            pixels[top >= SATURATED_LEVEL] = 255        # a saturated pixel (or a block with one) is marked 255, a value the camera never gives: the page draws it red
        else:
            gamma, invert = p["gamma"], p["invert"]
            if p["static"]:
                lo, hi = p["lo"], p["hi"]
            else:
                lo, hi = (float(v) for v in np.percentile(crop[::2, ::2], (p["clip"], 100.0 - p["clip"])))
            if not hi > lo:
                hi = lo + 1e-9
            g = np.subtract(crop, np.float32(lo), dtype=np.float32)
            g *= np.float32(LUT_BITS / (hi - lo))
            np.clip(g, 0, LUT_BITS, out=g)
            pixels = curve(gamma, invert)[g.astype(np.uint16)]
        t2 = time.perf_counter()
        rows = np.zeros((pixels.shape[0], pixels.shape[1] + 1), np.uint8)    # each PNG row starts with a filter byte
        rows[:, 1:] = pixels
        desc = ("CANARY preview, not for quantitative use; source={}; view={}; z_mm={:.3f}; wavelength_nm={:g}; pixel_um={:g}; n={:g}; "
                "offset_mm={:g}; region={},{},{},{} proc={}; contrast={} lo={:.6g} hi={:.6g} gamma={:g} inverted={:d}").format(
            name, view, p["z"], p["wavelength_nm"], p["pixel_um"], p["n"], p["offset_mm"], x * proc, y * proc, w * proc, h * proc,
            proc, "static" if p["static"] else "auto", lo, hi, gamma, invert)
        out = png.encode_raw(pixels.shape[1], pixels.shape[0], rows.tobytes(), desc, 1)
        t3 = time.perf_counter()
        return out, {"recon": t1 - t0, "scale": t2 - t1, "png": t3 - t2, "cache": "hit" if hit else "miss",
                     "lo": lo, "hi": hi, "source": name, "view": view,
                     "frame": int(sid.split(":")[1]) if sid.startswith("live:") else 0}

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
            for cache in (self._frames, self._plans, self._planes, self._names):
                cache.clear()
