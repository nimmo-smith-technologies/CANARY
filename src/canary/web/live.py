"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The live camera for the preview page (issue #40), for bench testing: the camera runs while the page is open, the
preview shows the latest frame (raw, with a recorded background removed, or reconstructed at a chosen depth), and a
background can be recorded as a fixed number of frames with summary statistics.

One connection owns the live camera at a time. It holds the camera lock (camera_lock.py) for the whole session, so
an acquisition or a capture is refused meanwhile, and the other connections are told it is in use. The session ends
when its owner stops it, when the owner has not been heard from for IDLE_S (a closed page, a lost link), after MAX_S,
on a camera fault, when the battery is low, or when the web service stops (shutdown(): the camera supply and triggers
are switched off, which a killed process would not do). The camera trigger rate is set by the PRU firmware (5 Hz); the
page takes the latest frame about twice a second, and a background is recorded from every tenth frame.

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
import tempfile
import threading
import time
from pathlib import Path

import camera_lock
import optics
from camera_lock import CameraBusy, CameraLock
from hardware import EXPOSURE_MIN_US, HEIGHT, LASER_OFFSET_US, WIDTH, Hardware, patch_laser_timing
from web import preview
from web.capture import CAMERA_WAIT_S, FRAME_TIMEOUT_S, BoostSettle

CID_RE = re.compile(r"^[A-Za-z0-9]{4,32}$")
IDLE_S = 15.0
MAX_S = 900.0
LIVE_EXPOSURE_US = EXPOSURE_MIN_US   # the live camera runs with the laser off, so the room light is all it sees: the shortest exposure (the one used with the laser)
                                     # keeps it from saturating; the 10 ms default of the camera clips the whole frame in an open enclosure
LIVE_LASER_OFFSET_US = LASER_OFFSET_US           # in the middle of the camera's exposure window; the current, pulse width and gain are the saved settings (optics.py)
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


class LiveCamera:
    def __init__(self, hw_factory=Hardware, lock_path=camera_lock.LOCK_FILE, settle=None, battery=None, idle_s=IDLE_S,
                 max_s=MAX_S, clock=time.monotonic, wall=time.time, bg_frames=BG_FRAMES, bg_interval_s=BG_INTERVAL_S, settings=optics.load):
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
                if now - self._last_seen > self.idle_s:
                    reason = "no page was watching it"
                    break
                if now - self._started > self.max_s:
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
