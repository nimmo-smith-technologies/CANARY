"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The live camera for the preview page (issue #40), for bench testing: the camera runs while the page is open, the
preview shows the latest frame (raw, with a recorded background removed, or reconstructed at a chosen depth), and a
background can be recorded as a fixed number of frames with summary statistics.

One connection owns the live camera at a time. It holds the camera lock (camera_lock.py) for the whole session, so
an acquisition or a capture is refused meanwhile, and the other connections are told it is in use. The session ends
when its owner stops it, when the owner has not been heard from for IDLE_S (a closed page, a lost link), after MAX_S if one is set (none by default),
on a camera fault, when the battery is low, or when the web service stops (shutdown(): the camera supply and triggers
are switched off, which a killed process would not do). The camera trigger rate is set by the PRU firmware (5 Hz); the
page takes the latest frame about twice a second, and a background is recorded from every tenth frame.

Auto save. While the camera runs the owner can arm an auto save (AutoSave): when a large dark object enters the view (at least a chosen percentage of the watched part of the image, the central two thirds each way,
30 % darker than the learned background; an object clipped at the edge does not count until it is inside), a run is recorded, starting with the frame that showed it and going on while the dark area stays above the threshold (at least a chosen number of frames, 10 by default, and at most 1500);
then it waits for the view to clear (or 30 s) before it can trigger again.

Recording. While the camera runs, the owner can record: every frame (or one in every N, the page's "every Nth frame": the camera still runs at 5 Hz for the display, the run's rate is 5 / N Hz) is then also written as a TIFF with the acquisition's metadata trailer into a new run
directory of the data store (named by its start time, with an events.log), so the run is listed, previewed, downloaded and processed like one from an acquisition. It stops when
the owner stops it, when the session ends for any reason, when the free space reaches the reserve, or when a write fails; the session itself carries on in the last two cases.

The laser is pulsed only when the page asks for it (start with "laser": true, after the user has confirmed), with the saved current and
pulse width (optics.py; a current of 0 means no laser), in step with the frames; stopping the session, for any reason, sets the current to zero and parks the trigger
firmware first. Without it the frames are not laser-illuminated.

Background. A background is recorded on request as a fixed number of frames (BG_FRAMES, one every BG_INTERVAL_S,
10 frames at 0.5 Hz by default, so 18 s), then recording stops and the summary statistics are shown: the mean level
and its range, how much is saturated or dark, the noise per pixel and of the average, and how much the scene changed
while it was recorded (the mean brightness change, and the difference between the mean of the first and of the last
frames next to what noise alone would give). The verdict thresholds are starting values to be tuned on real data (the
first real frames, from a camera looking out of a window, changed by about 3 grey levels in 25 s). The mean image is
what the "background removed" view and the reconstruction divide by.
"""
import collections
import math
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import camera_lock
import datastore
import optics
import storage
from acquisition import write_tiff_gray8
from camera_lock import CameraBusy, CameraLock
from hardware import EXPOSURE_MIN_US, HEIGHT, LASER_OFFSET_US, PIXEL_UM, WIDTH, Hardware, patch_laser_timing, y_plane
from sensors import format_fields
from web import preview
from web.capture import CAMERA_WAIT_S, FRAME_TIMEOUT_S, BoostSettle

CID_RE = re.compile(r"^[A-Za-z0-9]{4,32}$")
IDLE_S = 30.0
MAX_S = None              # no time limit on a session (it was 900 s until 2026-11-27); a number of seconds sets one
LIVE_EXPOSURE_US = EXPOSURE_MIN_US   # the live camera runs with the laser off, so the room light is all it sees: the shortest exposure (the one used with the laser)
                                     # keeps it from saturating; the 10 ms default of the camera clips the whole frame in an open enclosure
LIVE_LASER_OFFSET_US = LASER_OFFSET_US           # in the middle of the camera's exposure window; the current, pulse width and gain are the saved settings (optics.py)
REC_RATE_HZ = 5.0         # the trigger rate of the live camera (the PRU firmware's), recorded in each frame's metadata
REC_STORAGE_CHECK_S = 2.0
REC_KEEP_MAX = 1000       # the largest 'every Nth frame' a recording may keep (5 Hz: one frame in 200 s)
REC_SENSOR_S = 1.0        # how often the pressure and temperature are read while recording (the read opens the I2C bus: too slow for every frame)
FRAME_POLL_S = 0.5        # how long the loop waits for a frame before looking at the stop request again
BATTERY_STOP_MV = 3600
BATTERY_CHECK_S = 30.0
BG_FRAMES = 10
BG_INTERVAL_S = 2.0         # 0.5 Hz
BG_SUBSAMPLE = 2            # the noise statistics use every second pixel in each direction
SATURATED_LEVEL = 250       # grey level at or above which a pixel counts as saturated
SATURATED_WARN_PCT = 1.0
DARK_WARN_LEVEL = 10.0      # mean level below which the image is too dark to be a useful background
DRIFT_RATIO = 1.5           # first-half against second-half difference, relative to the noise alone
DRIFT_ABS = 0.3             # grey levels rms: a smaller change is accepted whatever the noise
BRIGHTNESS_PCT = 1.0        # change in the mean level over the recording, percent of the level, above which it is "changing"
BRIGHTNESS_ABS = 0.5        # ... or grey levels, whichever is larger


class LiveBusy(CameraBusy):
    """The live camera belongs to another connection."""


class Background:
    """A background recorded as a fixed number of frames, and its summary statistics."""

    def __init__(self, frames=BG_FRAMES, interval_s=BG_INTERVAL_S):
        self.target = frames
        self.interval_s = interval_s
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self.state = "none"          # none, recording, done
            self._frames = []
            self._last = None
            self._mean = None
            self._stats = None

    def start(self):
        self.reset()
        with self._lock:
            self.state = "recording"

    def offer(self, y, now):
        """A live frame arrives (2-D uint8 array): keep it if recording and it is time for the next one."""
        with self._lock:
            if self.state != "recording" or (self._last is not None and now - self._last < self.interval_s):
                return
            self._frames.append(y)       # the camera hands over a new array for every frame
            self._last = now
            if len(self._frames) >= self.target:
                self._finish()

    def _finish(self):
        np, _ = preview._numpy()
        n = len(self._frames)
        total = np.zeros(self._frames[0].shape, np.uint32)
        for y in self._frames:
            np.add(total, y, out=total)
        mean = total.astype(np.float32) / np.float32(n)
        sub = np.stack([y[::BG_SUBSAMPLE, ::BG_SUBSAMPLE] for y in self._frames]).astype(np.float32)
        series = sub.mean(axis=(1, 2))
        # the noise per pixel is measured after taking out the brightness change common to the whole frame, which would
        # otherwise be counted as noise and hide itself
        sigma = (sub - (series - series.mean())[:, None, None]).std(axis=0, ddof=1)
        half = n // 2
        drift = float(np.sqrt(((sub[half:].mean(axis=0) - sub[:half].mean(axis=0)) ** 2).mean()))
        expected = float(np.median(sigma)) * math.sqrt(1.0 / half + 1.0 / (n - half))
        change = float(np.polyfit(np.arange(n), series, 1)[0] * (n - 1))        # fitted change in mean level over the recording
        level = float(mean.mean())
        sat = float((mean >= SATURATED_LEVEL).mean() * 100.0)
        dark = float((mean <= 5).mean() * 100.0)
        p1, p99 = (float(v) for v in np.percentile(mean[::BG_SUBSAMPLE, ::BG_SUBSAMPLE], (1, 99)))
        steady = abs(change) <= max(BRIGHTNESS_ABS, BRIGHTNESS_PCT / 100.0 * level)
        agree = drift <= DRIFT_ABS or drift <= DRIFT_RATIO * expected
        stable = steady and agree
        verdict = []
        if stable:
            verdict.append(["ok", "stable: the brightness did not change and the first and last frames agree"])
        elif not steady:
            verdict.append(["warn", "changing: the mean brightness changed by {:+.1f} grey levels ({:+.1f} %) while it was recorded".format(
                change, 100.0 * change / level if level else 0.0)])
        else:
            verdict.append(["warn", "changing: the first and last frames differ more than noise explains"])
        if sat > SATURATED_WARN_PCT:
            verdict.append(["warn", "{:.1f} % of the pixels are saturated (at or above {}): reduce the light".format(sat, SATURATED_LEVEL)])
        if level < DARK_WARN_LEVEL:
            verdict.append(["warn", "very dark: the mean level is only {:.1f}".format(level)])
        self._mean = mean
        self._stats = {"frames": n, "interval_s": self.interval_s, "duration_s": round((n - 1) * self.interval_s, 1),
                       "mean_level": level, "p1": p1, "p99": p99, "saturated_pct": sat, "dark_pct": dark,
                       "sigma_median": float(np.median(sigma)), "sigma_p95": float(np.percentile(sigma, 95)),
                       "sigma_mean": float(np.median(sigma)) / math.sqrt(n), "drift_rms": drift, "drift_expected": expected,
                       "brightness_change": change, "brightness_change_pct": 100.0 * change / level if level else 0.0,
                       "stable": bool(stable), "verdict": verdict}
        self._frames = []
        self.state = "done"

    def status(self):
        with self._lock:
            return {"state": self.state, "frames": len(self._frames) if self.state == "recording" else (self._stats or {}).get("frames", 0),
                    "target": self.target, "interval_s": self.interval_s, "stats": self._stats}

    def mean(self):
        """(mean image as float32, number of frames) once recorded, else None."""
        with self._lock:
            return (self._mean, self._stats["frames"]) if self.state == "done" else None


AUTO_DARK_DROP = 0.30       # a pixel block counts as dark when it is this much darker than the background (and at least AUTO_MIN_DROP grey levels)
AUTO_MIN_DROP = 12.0
AUTO_BLOCK = 8              # the detection works on the mean of 8 x 8 pixel blocks (less noise, much less to compute)
AUTO_WARM = 10              # frames used to learn the background before anything can trigger
AUTO_ALPHA = 0.02           # how fast the background follows slow changes (per frame, only where nothing is dark)
AUTO_REARM_S = 30.0         # after a burst, the detector waits until the view is clear again, or this long, before it can trigger again
AUTO_REGION = (1.0 / 6.0, 1.0 / 6.0, 5.0 / 6.0, 5.0 / 6.0)   # the part of the image that is watched (x0, y0, x1, y1 as fractions): the central two thirds each way, so that an object clipped at the edge does not trigger
AUTO_HANG = 2               # a run goes on until the dark area has been below the threshold for this many frames (and the minimum number of frames is written)
AUTO_MAX_FRAMES = 1500      # the longest run (5 minutes at 5 Hz); the next is started after the view has cleared
AUTO_AREA_RANGE = (0.5, 50.0)   # percent of the image that must be dark
AUTO_FRAMES_RANGE = (1, 100)


class AutoSave:
    """Watches the live frames for a large dark object entering the view: it learns a background (the frames' blockwise mean, followed slowly where nothing is dark) and reports a
    trigger when at least `area_frac` of the watched region (AUTO_REGION: the central two thirds each way) is darker than it by AUTO_DARK_DROP. The run that follows goes on while that holds (`object_gone` says when it has been below for
    AUTO_HANG frames); after it, it holds off until the view is clear again for two frames, or AUTO_REARM_S. Pure: `update` takes the blockwise-mean frame (a float array), the time and
    whether a recording is running."""

    def __init__(self, area_frac, drop=AUTO_DARK_DROP, rearm_s=AUTO_REARM_S):
        self.area_frac, self.drop, self.rearm_s = area_frac, drop, rearm_s
        self.bg = None
        self.n = 0
        self.state = "watching"             # watching, burst (a recording is running), clearing (waiting for the view to clear)
        self.dark = 0.0                     # the dark fraction of the latest frame
        self.triggers = 0
        self.last_trigger = None
        self._hold_until = 0.0
        self._clear = 0
        self._below = 0

    def object_gone(self):
        return self._below >= AUTO_HANG

    def update(self, small, now, recording):
        np, _ = preview._numpy()
        self.n += 1
        if self.bg is None:
            self.bg = small.astype(np.float32).copy()
            return False
        mask = small < self.bg - np.maximum(self.bg * self.drop, AUTO_MIN_DROP)
        h, w = mask.shape
        x0, y0, x1, y1 = AUTO_REGION
        self.dark = float(mask[int(h * y0):int(round(h * y1)), int(w * x0):int(round(w * x1))].mean())     # only the dark inside the watched region counts
        if self.state == "burst":
            self._below = 0 if self.dark >= self.area_frac else self._below + 1
            if not recording:
                self.state, self._hold_until, self._clear = "clearing", now + self.rearm_s, 0
            return False
        if self.state == "clearing":
            self._clear = self._clear + 1 if self.dark < self.area_frac * 0.5 else 0
            if self._clear >= 2 or now >= self._hold_until:
                self.state = "watching"
            return False
        if self.n > AUTO_WARM and self.dark >= self.area_frac:
            self.state, self.last_trigger = "burst", now
            self._below = 0
            self.triggers += 1
            return True
        alpha = AUTO_ALPHA if self.n > AUTO_WARM else 1.0 / self.n
        keep = ~mask
        self.bg[keep] += alpha * (small[keep] - self.bg[keep])
        return False

    def failed(self, now):
        """The burst could not start (no room, say): wait for the view to clear as after a burst."""
        self.state, self._hold_until, self._clear = "clearing", now + self.rearm_s, 0


class LiveCamera:
    def __init__(self, hw_factory=Hardware, lock_path=camera_lock.LOCK_FILE, settle=None, battery=None, idle_s=IDLE_S,
                 max_s=MAX_S, clock=time.monotonic, wall=time.time, bg_frames=BG_FRAMES, bg_interval_s=BG_INTERVAL_S, settings=optics.load,
                 record_root=datastore.default_output_root, record_context=None, write_frame=write_tiff_gray8,
                 disk_free=lambda path: shutil.disk_usage(path).free, min_free_bytes=storage.DEFAULT_RESERVE_BYTES):
        self.hw_factory = hw_factory
        self.settings = settings        # callable: the laser and camera settings (optics.py), read when a session starts
        self.lock_path = lock_path
        self.settle = settle or BoostSettle()
        self.battery = battery          # callable: battery mV or None
        self.idle_s = idle_s
        self.max_s = max_s
        self.clock = clock
        self.wall = wall
        self.background = Background(bg_frames, bg_interval_s)
        self.record_root = record_root          # callable: the data store's directory
        self.record_context = record_context    # callable: {"system_id": text or None, "aux": metadata text, "sensor_reader": an object with read() -> (dbar, deg C) or None}
        self.write_frame = write_frame
        self.disk_free = disk_free
        self.min_free_bytes = min_free_bytes
        self._rec = None                        # the recording in progress (see record_start), None when there is none
        self._auto = None                       # the auto-save watcher (AutoSave) while it is armed
        self._auto_cfg = None
        self._auto_last = None                  # the run the last burst wrote
        self._auto_error = None                 # why the last burst could not start
        self._rec_lock = threading.Lock()
        self.recorded = None                    # what the last recording of this session wrote, for the page
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._reset_state()

    def _reset_state(self):
        self.state = "stopped"          # stopped, starting, running, stopping
        self.laser = False              # this session pulses the laser
        self._opt = dict(optics.DEFAULTS)   # the settings it runs with
        self.owner = None
        self.error = None
        self.ended = None               # why the last session ended, for its owner's page
        self.frames = 0
        self._frame = None
        self._frame_id = 0
        self._frame_time = 0.0
        self._times = collections.deque(maxlen=12)
        self._last_seen = 0.0
        self._started = 0.0
        self.recorded = None
        self._auto = None
        self._auto_cfg = None
        self._auto_last = None

    # -- the owner's controls -------------------------------------------------------------------------------------
    def start(self, cid, laser=False):
        """Start the camera for connection `cid`, with the laser pulsing in step with the frames if `laser`. LiveBusy if another connection has it, CameraBusy if an acquisition
        or a capture does, PreviewUnavailable without numpy and scipy."""
        if not CID_RE.match(cid or ""):
            raise ValueError("a connection id is needed")
        preview._numpy()
        with self._lock:
            if self.state != "stopped":
                if self.owner == cid:
                    return
                raise LiveBusy("the live camera is in use by another connection")
            lock = CameraLock("live preview", self.lock_path).acquire()
            self._reset_state()
            self._opt = self.settings()
            self.laser = bool(laser) and self._opt["laser_duty"] > 0       # a laser current of 0 means no laser
            self.background.reset()
            self._stop.clear()
            self.state, self.owner = "starting", cid
            self._last_seen = self._started = self.clock()
            self._thread = threading.Thread(target=self._run, args=(lock,), daemon=True, name="live-camera")
            self._thread.start()

    def stop(self, cid):
        if self.state == "stopped":
            return
        if cid != self.owner:
            raise LiveBusy("the live camera belongs to another connection")
        self._stop.set()

    def shutdown(self, timeout=6.0):
        """Stop a running session and wait for the camera and triggers to be switched off (the service is stopping: a
        boost left on by a killed process stays on)."""
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def background_action(self, cid, action):
        """record (a new background, replacing any) or clear."""
        if cid != self.owner or self.state == "stopped":
            raise LiveBusy("the live camera is not yours")
        if action == "record":
            self.background.start()
        elif action == "clear":
            self.background.reset()
        else:
            raise ValueError("action must be record or clear")

    def record(self, cid, action, keep_every=1):
        """start or stop recording the frames to a run of the data store (the camera must be running). keep_every: one frame in this many is
        written (1 = every frame; the camera runs at REC_RATE_HZ whatever it is, so the recording's rate is REC_RATE_HZ / keep_every)."""
        if cid != self.owner or self.state == "stopped":
            raise LiveBusy("the live camera is not yours")
        if action == "start":
            if isinstance(keep_every, bool) or not isinstance(keep_every, int) or not 1 <= keep_every <= REC_KEEP_MAX:
                raise ValueError("record every Nth frame: N must be a whole number from 1 to {}".format(REC_KEEP_MAX))
            self._record_start(keep_every)
        elif action == "stop":
            self._record_stop("stopped")
        else:
            raise ValueError("action must be start or stop")

    def auto_save(self, cid, action, area_pct=3.0, frames=10):
        """arm or disarm the auto save: while armed (and no recording is running), when at least area_pct percent of the image goes dark, a run is recorded, starting with the frame
        that showed the dark object, for as long as the dark area stays above that (at least `frames` frames). The camera must be running."""
        if cid != self.owner or self.state == "stopped":
            raise LiveBusy("the live camera is not yours")
        if action == "start":
            if isinstance(area_pct, bool) or not isinstance(area_pct, (int, float)) or not AUTO_AREA_RANGE[0] <= area_pct <= AUTO_AREA_RANGE[1]:
                raise ValueError("the dark area must be a number from {:g} to {:g} percent".format(*AUTO_AREA_RANGE))
            if isinstance(frames, bool) or not isinstance(frames, int) or not AUTO_FRAMES_RANGE[0] <= frames <= AUTO_FRAMES_RANGE[1]:
                raise ValueError("the number of frames must be a whole number from {} to {}".format(*AUTO_FRAMES_RANGE))
            preview._numpy()
            self._auto_cfg = {"area_pct": float(area_pct), "frames": frames}
            self._auto = AutoSave(area_pct / 100.0)
        elif action == "stop":
            self._auto = None
        else:
            raise ValueError("action must be start or stop")

    def _auto_check(self, y, now):
        """Look at one frame (called from the session's loop, before it is recorded): start a burst if a large dark object has entered the view."""
        auto = self._auto
        if auto is None:
            return
        np, _ = preview._numpy()
        k = AUTO_BLOCK
        h, w = y.shape
        small = y[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k).mean(axis=(1, 3), dtype=np.float32)
        triggered = auto.update(small, now, self._rec is not None)
        rec = self._rec
        if auto.state == "burst" and rec is not None and rec.get("source") == "live_autosave":       # the run goes on while the dark object is in shot, at least the set number of frames
            frames = self._auto_cfg["frames"]
            if rec["written"] >= AUTO_MAX_FRAMES:
                self._record_stop("the run reached its limit of {} frames".format(AUTO_MAX_FRAMES))
            elif auto.object_gone() and rec["written"] >= frames:
                self._record_stop("the dark object left the view")
        if triggered:
            try:
                self._record_start(1, limit=None, source="live_autosave")
                self._auto_last = self._rec["name"] if self._rec is not None else None
            except (ValueError, OSError) as exc:
                auto.failed(now)
                self._auto_error = str(exc)

    def _record_start(self, keep_every=1, limit=None, source="live_record"):
        with self._rec_lock:
            if self._rec is not None:
                return
            if self.state != "running":
                raise ValueError("the camera is still starting: record when the image appears")
            root = Path(self.record_root())
            now = self.wall()
            name = stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
            n = 1
            while (root / name).exists():           # a second run starting in the same second: _2, _3, ...
                n += 1
                name = "{}_{}".format(stamp, n)
            out = root / name
            free = self.disk_free(root if root.is_dir() else root.parent)
            cap = storage.capacity(free, self.min_free_bytes, storage.FRAME_BYTES_ESTIMATE, REC_RATE_HZ / keep_every)
            if cap["frames"] < 1:
                raise ValueError("there is no room to record: the free space is at the reserve")
            out.mkdir(parents=True, exist_ok=False)
            ctx = (self.record_context() if self.record_context else None) or {}
            opt = self._opt
            laser = self.laser
            rec = {"dir": out, "name": name, "limit": limit, "source": source, "written": 0, "seen": 0, "keep": keep_every, "bytes": 0, "started": now, "next_storage": self.clock() + REC_STORAGE_CHECK_S,
                   "frame_bytes": storage.FRAME_BYTES_ESTIMATE, "system_id": ctx.get("system_id") or "NA", "aux": ctx.get("aux") or "",
                   "duty": opt["laser_duty"] if laser else 0.0, "pulse": opt["laser_pulse_us"], "gain": opt["gain"],
                   "sensors": (None, None, None), "sensor_stop": threading.Event(), "events": None}
            try:
                rec["events"] = open(out / datastore.EVENTS_NAME, "a")
            except OSError:
                pass
            reader = ctx.get("sensor_reader")
            if reader is not None:
                threading.Thread(target=self._record_sensors, args=(rec, reader), daemon=True, name="live-record-sensors").start()
            if source == "live_autosave":
                self._rec_event(rec, "auto save: a large dark object entered the view ({:.1f} % of the image dark, trigger at {:.1f} %): recording while it is in shot, at least {} frames".format(
                    100.0 * (self._auto.dark if self._auto is not None else 0.0), 100.0 * (self._auto.area_frac if self._auto is not None else 0.0),
                    self._auto_cfg["frames"] if self._auto_cfg else 0))
            self._rec_event(rec, "start: live camera, {:g} Hz{}, free space {:.1f} GB (reserve {:.1f} GB: room for about {} images, {:.0f} min)".format(
                REC_RATE_HZ / keep_every, "" if keep_every == 1 else " (every {}th frame of the camera's {:g} Hz)".format(keep_every, REC_RATE_HZ), free / 1e9, self.min_free_bytes / 1e9, cap["frames"], cap["seconds"] / 60))
            self._rec_event(rec, "system ID: {}".format(rec["system_id"]))
            if rec["aux"]:
                self._rec_event(rec, "auxiliary data: {}".format(rec["aux"].rstrip(";")))
            self._rec_event(rec, "laser: {}".format("off" if rec["duty"] <= 0 else "duty {:g} %, {:g} us pulse {:g} us after each trigger".format(
                rec["duty"], rec["pulse"], LIVE_LASER_OFFSET_US)) + "; exposure {:g} us, gain {:g}".format(LIVE_EXPOSURE_US, rec["gain"]))
            self.recorded = None
            self._rec = rec

    def _record_sensors(self, rec, reader):
        while not rec["sensor_stop"].is_set():
            try:
                p, t = reader.read()
                rec["sensors"] = (p, t, self.clock())
            except Exception:
                pass
            rec["sensor_stop"].wait(REC_SENSOR_S)

    def _rec_event(self, rec, text):
        if rec["events"] is not None:
            try:
                rec["events"].write("{} {}\n".format(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.wall())), text))
                rec["events"].flush()
            except OSError:
                pass

    def _record_frame(self, raw, now):
        """Write one frame to the recording, if there is one (called from the session's loop)."""
        with self._rec_lock:
            rec = self._rec
            if rec is None:
                return
            rec["seen"] += 1
            if (rec["seen"] - 1) % rec["keep"]:                  # not one of the frames to keep: the first is kept, then every keep-th after it
                return
            wall = self.wall()
            p, t, taken = rec["sensors"]
            age = None if taken is None else max(0.0, now - taken)
            desc = ("seq={};unix_ts={:.6f};rate_hz={:g};pixel_um={:g};laser_duty_pct={:g};laser_pulse_us={:g};laser_offset_us={:g};"
                    "exposure_us={:g};gain={:g};{};{}system_id={};orientation=rot180;source={}").format(
                rec["written"], wall, REC_RATE_HZ / rec["keep"], PIXEL_UM, rec["duty"], rec["pulse"], LIVE_LASER_OFFSET_US, LIVE_EXPOSURE_US, rec["gain"],
                format_fields(p, t, age), rec["aux"], rec["system_id"], rec["source"])
            fname = "frame_{}_{:03d}ms_{:06d}.tiff".format(time.strftime("%Y%m%dT%H%M%S", time.gmtime(wall)), int((wall % 1) * 1000), rec["written"])
            try:
                self.write_frame(rec["dir"] / fname, y_plane(raw), desc)
                try:
                    rec["frame_bytes"] = (rec["dir"] / fname).stat().st_size
                except OSError:
                    pass
            except OSError as exc:
                self._record_end(rec, "failed: {}".format(exc))
                return
            rec["written"] += 1
            rec["bytes"] += rec["frame_bytes"]
            if rec["limit"] is not None and rec["written"] >= rec["limit"]:
                self._record_end(rec, "burst of {} frames complete".format(rec["limit"]))
                return
            if now >= rec["next_storage"]:
                rec["next_storage"] = now + REC_STORAGE_CHECK_S
                free = self.disk_free(rec["dir"])
                if free - int(rec["frame_bytes"] * REC_RATE_HZ / rec["keep"] * REC_STORAGE_CHECK_S) <= self.min_free_bytes:
                    self._record_end(rec, "the free space reached the reserve")

    def _record_stop(self, why):
        with self._rec_lock:
            if self._rec is not None:
                self._record_end(self._rec, why)

    def _record_end(self, rec, why):
        """Finish the recording (the caller holds _rec_lock)."""
        secs = self.wall() - rec["started"]
        self.recorded = {"run": rec["name"], "keep_every": rec["keep"], "frames": rec["written"], "seconds": round(secs, 1), "bytes": rec["bytes"], "ended": why}   # before the recording stops being "active"
        self._rec = None
        rec["sensor_stop"].set()
        self._rec_event(rec, "stop: {} frames in {:.1f} s ({})".format(rec["written"], secs, why))
        if rec["events"] is not None:
            try:
                rec["events"].close()
            except OSError:
                pass

    def is_owner(self, cid):
        return self.state != "stopped" and cid == self.owner

    def touch(self, cid):
        if cid == self.owner:
            self._last_seen = self.clock()

    # -- what the page reads --------------------------------------------------------------------------------------
    def frame(self):
        """(frame number, 2-D uint8 array or None, arrival time). The array is not changed afterwards."""
        with self._lock:
            return self._frame_id, self._frame, self._frame_time

    def status(self, cid=None):
        with self._lock:
            times = list(self._times)
            out = {"active": self.state != "stopped", "state": self.state, "owner": self.state != "stopped" and cid == self.owner,
                   "frames": self.frames, "frame_id": self._frame_id, "error": self.error, "ended": self.ended}
        out["fps"] = round((len(times) - 1) / (times[-1] - times[0]), 2) if len(times) > 1 and times[-1] > times[0] else 0.0
        out["laser"] = bool(self.laser and out["active"])
        opt = self._opt if out["active"] else self.settings()
        out["laser_settings"] = {"duty_percent": opt["laser_duty"], "pulse_us": opt["laser_pulse_us"], "gain": opt["gain"]}
        out["background"] = self.background.status()
        rec = self._rec
        out["recording"] = ({"active": True, "run": rec["name"], "keep_every": rec["keep"], "frames": rec["written"], "bytes": rec["bytes"],
                             "seconds": round(self.wall() - rec["started"], 1)} if rec is not None and out["active"] else {"active": False})
        auto = self._auto
        out["auto"] = ({"armed": True, "state": auto.state, "dark_pct": round(100.0 * auto.dark, 1), "area_pct": self._auto_cfg["area_pct"], "frames": self._auto_cfg["frames"], "region": list(AUTO_REGION),
                        "triggers": auto.triggers, "last_run": self._auto_last, "error": self._auto_error} if auto is not None and out["active"] else {"armed": False})
        out["recorded"] = self.recorded                # what the last recording wrote (kept after the session ends, until the next one starts)
        if out["owner"]:
            self.touch(cid)
        return out

    # -- the session ----------------------------------------------------------------------------------------------
    def _run(self, lock):
        hw = None
        reason = None
        try:
            np, _ = preview._numpy()
            hw = self.hw_factory()
            cam = getattr(hw, "camera", None)
            if hasattr(cam, "exposure_us"):
                cam.exposure_us = LIVE_EXPOSURE_US
            if hasattr(cam, "gain"):
                cam.gain = self._opt["gain"]
            self.settle.wait()
            hw.boost_on()
            if not hw.wait_camera(CAMERA_WAIT_S):
                raise RuntimeError("the camera did not appear after its supply was enabled")
            hw.camera_setup()
            if self.laser:      # a copy of the trigger firmware with the laser's timing written in (as the acquisition does)
                patched = Path(tempfile.gettempdir()) / "canary-fw" / "camera_trigger_laser.out"
                patch_laser_timing(hw.pru.firmware_for_rate(5), patched, LIVE_LASER_OFFSET_US, self._opt["laser_pulse_us"])
                hw.pru.firmware = str(patched)
            hw.triggers_start()
            if self.laser:
                hw.laser_set(self._opt["laser_duty"])   # after the triggers: starting them zeroes the current setting
            hw.start_stream()
            with self._lock:
                self.state = "running"
            next_battery = last_frame = self.clock()
            next_battery += BATTERY_CHECK_S
            while not self._stop.is_set():
                raw = hw.read_frame(FRAME_POLL_S)       # a partial frame is kept for the next call
                now = self.clock()
                if raw is None:
                    if now - last_frame > FRAME_TIMEOUT_S:
                        raise RuntimeError("no frame arrived within {} s".format(FRAME_TIMEOUT_S))
                    continue
                last_frame = now
                y = np.frombuffer(raw, np.uint8)[0::2].reshape(HEIGHT, WIDTH)[::-1, ::-1].copy()    # as seen from the camera end, as the stored frames are
                with self._lock:
                    self._frame, self._frame_time = y, self.wall()
                    self._frame_id += 1
                    self.frames += 1
                    self._times.append(now)
                self.background.offer(y, now)
                self._auto_check(y, now)
                if self._rec is not None:
                    self._record_frame(raw, now)
                if now - self._last_seen > self.idle_s:
                    reason = "no page was watching it"
                    break
                if self.max_s is not None and now - self._started > self.max_s:
                    reason = "it reached its time limit of {:.0f} minutes".format(self.max_s / 60)
                    break
                if self.battery is not None and now >= next_battery:
                    next_battery = now + BATTERY_CHECK_S
                    mv = self.battery()
                    if mv is not None and mv < BATTERY_STOP_MV:
                        reason = "the battery is low ({:.2f} V)".format(mv / 1000.0)
                        break
        except Exception as exc:
            self.error = str(exc) or exc.__class__.__name__
        finally:
            self._record_stop("the camera stopped" + (": " + reason if reason else (": " + self.error if self.error else "")))
            with self._lock:
                self.state = "stopping"
            if hw is not None:
                for step in (hw.stop_stream, hw.triggers_stop, hw.boost_off):
                    try:
                        step()
                    except Exception:
                        pass
                self.settle.mark()
            lock.release()
            with self._lock:
                self.state = "stopped"
                self.owner = None
                self._frame = None
                self.ended = "stopped: " + reason if reason else (self.error and "stopped: " + self.error)
            self.background.reset()
