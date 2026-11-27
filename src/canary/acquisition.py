#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Acquisition loop (issues #15, #32): triggered camera capture to frames safely
on the microSD card, with the camera and trigger supply managed.

Switches the 5 V boost on (it powers the camera), loads the
PRU0 camera trigger firmware, then captures frames over USB1 and writes each
one as an individual uncompressed 8-bit grayscale TIFF with a metadata
trailer in the ImageDescription tag (timestamp, sequence number, absolute
pressure in dbar from the Bar30, temperature from the Celsius sensor, the
age of those readings, the instrument's system ID from
/etc/canary/system-id; NA when a sensor or the ID is missing, and a SHA-256
of the pixels and of that text, so each file can be checked for damage on its
own: see tools/verify_frames.py). Individual
files by design: each frame is a complete, independent file as soon as it is
written, so a power loss mid-run only risks the frame being captured (see
issues #10/#15).

While running it prints a progress line (frames written, measured frame
rate, recoveries). If no frame arrives for max(3 s, 3 frame periods) the
camera is treated as locked up (issue #32): the stream and triggers stop, the
boost is power-cycled, the camera is reconfigured, the triggers restart and
capture resumes with the sequence numbering continuing. After --max-recoveries
consecutive recoveries that produce no frame, the run aborts. Every such
event goes to events.log in the output directory.

On every exit path the triggers are stopped and the boost is switched off
(the camera supply), unless --keep-triggers is given. A hard kill (SIGKILL,
power loss) cannot do that: see hardware.py for the command-line tool.

5 Hz is the decided default rate (issues #10/#15). --rate selects 5, 1, 0.5 or 0.1 Hz (issue #31): it
loads the matching PRU trigger firmware (src/pru/camera_trigger), unless --firmware or --no-load-firmware
is given, in which case --rate only times the stall check. Each frame records the rate.

While it runs it holds the camera lock (camera_lock.py), so the web
interface's capture button cannot take over the camera, and it writes its state
(frames, rate, sensor values) to /dev/shm/canary-acquisition.json every 2 s for
the web interface to show.

Storage guard: a frame is about 1 MB, so 5 Hz fills the card at about 18 GB an hour.
The run does not start, and stops cleanly, when the free space reaches the reserve
(--min-free-mb, default 1024), which leaves room for the system's own files; it is
checked every 2 s and the run stops one check's worth of frames early, so the free
space does not go below the reserve. A write
that fails because the disk is full also ends the run this way. The free space and
what it can hold go into the state file for the web interface.

Exit status: 0 normal, 2 camera never appeared, 3 aborted after repeated
recoveries, 4 the camera is in use by another process, 5 the free space is at the
reserve (not started, or stopped), 6 the board is too warm to sample while docked with the cell not full (not started,
or stopped: thermal.py), 1 other failure.

Temperature guard (thermal.py): the cell may only be charged up to 45 C and the charger cannot be switched off, so while
docked, with the battery below 4.15 V, the run does not start at a board temperature (the RTC, which sits just above the
cell) of 44 C or more, and stops cleanly there; it can start again below 41 C. The guard polls in a thread every 10 s and
is not used with --no-thermal-guard.

Run on the board:
    python3 acquisition.py                      # run until Ctrl-C
    python3 acquisition.py --count 100           # stop after 100 frames
    python3 acquisition.py --output-dir ~/data   # override where frames land
"""
import argparse
import collections
import hashlib
import signal
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import errno
import json
import os
import shutil

import datastore
import auxdata
import optics
import storage
from camera_lock import CameraBusy, CameraLock, describe_holder
from hardware import (EXPOSURE_DEFAULT_US, EXPOSURE_MAX_US, EXPOSURE_MIN_US, GAIN_DEFAULT, GAIN_MAX, HEIGHT, LASER_MAX_DUTY_PERCENT, LASER_OFFSET_US,
                      LASER_PULSE_US, PIXEL_UM, RAW_FRAME_BYTES, WIDTH, Hardware, Pru, check_laser_timing, keep_every, patch_laser_timing, y_plane)
from identity import SYSTEM_ID_FILE, read_system_id
from sensors import format_fields, make_sampler
import thermal

STATUS_FILE = "/dev/shm/canary-acquisition.json"
EXIT_CAMERA_BUSY = 4
EXIT_STORAGE = 5  # not started, or stopped, because the free space is at the reserve
EXIT_TEMPERATURE = 6  # not started, or stopped, because the board is too warm to sample while docked (thermal.py)
STORAGE_CHECK_S = 2.0

PIXEL_BYTES = WIDTH * HEIGHT  # Y-plane only (OV9281 is monochrome)

STALL_MIN_S = 3.0           # no frame for this long (or 3 periods, if longer) is a stall
STARTUP_GRACE_S = 20.0      # time allowed for the first frame after a (re)start
CAMERA_WAIT_S = 30.0
READ_TIMEOUT_S = 0.5

_stop_requested = False


def _disk_free(path):
    """Bytes free to this user on the filesystem holding `path`."""
    return shutil.disk_usage(path).free


def _handle_stop_signal(signum, frame):
    global _stop_requested
    _stop_requested = True


HASH_FIELD = ";sha256="


def frame_digest(pixel_bytes, description):
    """SHA-256 (hex) of the pixels followed by the metadata text before the hash field."""
    h = hashlib.sha256(pixel_bytes)
    h.update(description.encode("ascii"))
    return h.hexdigest()


def write_tiff_gray8(path, pixel_bytes, description):
    """Minimal uncompressed 8-bit grayscale TIFF, metadata trailer in
    ImageDescription -- same format validated in the issue #10/#15 testing. The
    trailer ends with ";sha256=<hex>" covering the pixels and the rest of the
    trailer, so the time, pressure, temperature and system ID are protected too."""
    description = description + HASH_FIELD + frame_digest(pixel_bytes, description)
    desc_bytes = description.encode("ascii") + b"\x00"
    pixel_offset = 8
    ifd_offset = pixel_offset + len(pixel_bytes)
    TYPE_ASCII, TYPE_SHORT, TYPE_LONG, TYPE_RATIONAL = 2, 3, 4, 5
    tag_defs = [
        (256, TYPE_LONG, 1, WIDTH), (257, TYPE_LONG, 1, HEIGHT),
        (258, TYPE_SHORT, 1, 8), (259, TYPE_SHORT, 1, 1), (262, TYPE_SHORT, 1, 1),
        (270, TYPE_ASCII, len(desc_bytes), None), (273, TYPE_LONG, 1, pixel_offset),
        (277, TYPE_SHORT, 1, 1), (278, TYPE_LONG, 1, HEIGHT),
        (279, TYPE_LONG, 1, len(pixel_bytes)),
        (282, TYPE_RATIONAL, 1, None), (283, TYPE_RATIONAL, 1, None), (296, TYPE_SHORT, 1, 3),
    ]
    ifd_size = 2 + len(tag_defs) * 12 + 4
    extra_offset = ifd_offset + ifd_size
    offsets, extra, cur = {}, bytearray(), extra_offset
    offsets[270] = cur; extra += desc_bytes; cur += len(desc_bytes)
    if len(desc_bytes) % 2:
        extra += b"\x00"; cur += 1
    per_cm = struct.pack("<II", int(round(1e4 / PIXEL_UM * 1000)), 1000)      # pixels per centimetre (ResolutionUnit 3)
    offsets[282] = cur; extra += per_cm; cur += 8
    offsets[283] = cur; extra += per_cm; cur += 8

    out = bytearray(struct.pack("<2sHI", b"II", 42, ifd_offset))
    out += pixel_bytes
    ifd = bytearray(struct.pack("<H", len(tag_defs)))
    for tag, typ, count, val in tag_defs:
        if typ == TYPE_SHORT:
            value_field = struct.pack("<HH", val, 0)
        elif typ == TYPE_LONG:
            value_field = struct.pack("<I", val)
        else:
            value_field = struct.pack("<I", offsets[tag])
        ifd += struct.pack("<HHI", tag, typ, count) + value_field
    ifd += struct.pack("<I", 0)
    out += ifd + extra
    path.write_bytes(bytes(out))


class RateMonitor:
    """Measured frame rate over the most recent frames."""

    def __init__(self, window=10):
        self._times = collections.deque(maxlen=window)

    def add(self, t):
        self._times.append(t)

    def rate(self):
        if len(self._times) < 2 or self._times[-1] == self._times[0]:
            return 0.0
        return (len(self._times) - 1) / (self._times[-1] - self._times[0])

    def reset(self):
        self._times.clear()


class Acquisition:
    def __init__(self, hw, output_dir, count=None, rate_hz=5.0, max_recoveries=3,
                 keep_triggers=False, progress_interval=10.0, clock=time.time,
                 write_frame=write_tiff_gray8, out=print, should_stop=None, sensors=None,
                 system_id=None, aux=None, status_file=None, status_interval=2.0,
                 min_free_bytes=storage.DEFAULT_RESERVE_BYTES, disk_free=None, keep_every=1, laser_duty=0.0, thermal=None,
                 laser_offset_us=LASER_OFFSET_US, laser_pulse_us=LASER_PULSE_US, exposure_us=EXPOSURE_DEFAULT_US, gain=GAIN_DEFAULT):
        self.hw = hw
        self.laser_duty = laser_duty           # laser peak-current setting, percent PWM duty; 0 = laser off
        self.laser_offset_us = laser_offset_us # PLUS rising edge after the camera trigger's rising edge
        self.laser_pulse_us = laser_pulse_us   # PLUS width
        self.exposure_us = exposure_us         # the camera's exposure time
        self.gain = gain                       # the camera's gain control, 0 to 100
        self.output_dir = Path(output_dir)
        self.count = count
        self.keep_every = keep_every           # one frame in this many is written (0.1 Hz is every fifth frame of a 0.5 Hz trigger)
        self.received = 0
        self.stall_s = max(STALL_MIN_S, 3.0 / (rate_hz * keep_every))     # stalls are judged on the trigger period
        self.target_hz = rate_hz
        self.max_recoveries = max_recoveries
        self.keep_triggers = keep_triggers
        self.progress_interval = progress_interval
        self.clock = clock
        self.write_frame = write_frame
        self.out = out
        self.should_stop = should_stop or (lambda: _stop_requested)
        self.sensors = sensors
        self.system_id = system_id
        self.aux = auxdata.metadata(aux or {})            # "station_id=...;note=...;" or empty (auxdata.py)
        self.status_file = status_file
        self.status_interval = status_interval
        self.min_free_bytes = min_free_bytes
        self.disk_free = disk_free or _disk_free
        self.thermal = thermal                 # a thermal.ThermalGuard (or None: no temperature limit)
        self.frame_bytes = storage.FRAME_BYTES_ESTIMATE  # replaced by the size of the last frame written
        self._free_bytes = None
        self._started_unix = None
        self._event_lock = threading.Lock()
        self.written = 0
        self.recoveries = 0
        self.consecutive = 0  # recoveries since the last frame
        self.rate = RateMonitor()
        self._events = None

    def event(self, text):
        line = "{} {}".format(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())), text)
        with self._event_lock:
            if self._events is not None:
                try:
                    self._events.write(line + "\n")
                    self._events.flush()
                except OSError:
                    pass  # a full disk must not stop the run from reporting and shutting down
            self.out(line)

    def _start_capture(self):
        self.hw.camera_setup()
        self.hw.triggers_start()
        if self.laser_duty > 0:
            self.hw.laser_set(self.laser_duty)  # after the triggers: starting them zeroes the PWM
        self.hw.start_stream()
        self.rate.reset()

    def _publish_state(self, now=None):
        """Write the run's state for the web interface (atomically); a failure is not fatal."""
        if not self.status_file:
            return
        now = self.clock() if now is None else now
        p, t, age = self.sensors.snapshot(now) if self.sensors is not None else (None, None, None)
        state = {"running": True, "pid": os.getpid(), "system_id": self.system_id,
                 "output_dir": str(self.output_dir), "started_unix": self._started_unix,
                 "updated_unix": now, "frames": self.written, "rate_hz": round(self.rate.rate(), 3),
                 "target_hz": self.target_hz, "recoveries": self.recoveries,
                 "pressure_dbar": p, "temperature_c": t, "sensor_age_s": age}
        if self._free_bytes is not None:
            cap = storage.capacity(self._free_bytes, self.min_free_bytes, self.frame_bytes, self.target_hz)
            state.update({"free_bytes": cap["free_bytes"], "reserve_bytes": cap["reserve_bytes"],
                          "frame_bytes": cap["frame_bytes"], "frames_remaining": cap["frames"],
                          "seconds_remaining": cap["seconds"]})
        tmp = "{}.{}.tmp".format(self.status_file, os.getpid())
        try:
            with open(tmp, "w") as f:
                json.dump(state, f)
            os.replace(tmp, self.status_file)
        except OSError as exc:
            self.out("could not write the status file {}: {!r}".format(self.status_file, exc))
            self.status_file = None

    def _clear_state(self):
        if self.status_file:
            try:
                os.unlink(self.status_file)
            except OSError:
                pass

    def _recover(self, silent_for):
        self.recoveries += 1
        self.consecutive += 1
        self.event("stall: no frame for {:.1f} s after {} frames; recovery {} ({} in a row)".format(
            silent_for, self.written, self.recoveries, self.consecutive))
        self.hw.stop_stream()
        self.hw.triggers_stop()
        back = self.hw.power_cycle_camera()
        self.event("camera power cycled; camera {}".format("is back" if back else "did not come back"))
        if back:
            self._start_capture()
        return back

    def run(self):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._events = open(self.output_dir / "events.log", "a")
        code = 1
        try:
            code = self._run()
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                self.event("storage: the disk is full (a write failed after {} frames); stopping".format(self.written))
                code = EXIT_STORAGE
            else:
                self.event("failure: {!r}".format(exc))
                code = 1
        except Exception as exc:  # report, then fall through to the safe shutdown
            self.event("failure: {!r}".format(exc))
            code = 1
        finally:
            self._shutdown()
            self.event("finished: {} frames, {} recoveries, exit status {}".format(
                self.written, self.recoveries, code))
            self._events.close()
            self._clear_state()
        return code

    def _run(self):
        self.event("start: target {:.2f} Hz, stall timeout {:.1f} s".format(self.target_hz, self.stall_s))
        if self.system_id:
            self.event("system ID: {}".format(self.system_id))
        else:
            self.event("system ID unavailable: frames will carry system_id=NA")
        if self.aux:
            self.event("auxiliary data: {}".format(self.aux.rstrip(";")))
        self._free_bytes = self.disk_free(self.output_dir)
        cap = storage.capacity(self._free_bytes, self.min_free_bytes, self.frame_bytes, self.target_hz)
        self.event("storage: {:.1f} GB free, {:.1f} GB kept in reserve: room for about {} images, {:.0f} min at {:.2f} Hz".format(
            self._free_bytes / 1e9, self.min_free_bytes / 1e9, cap["frames"], cap["seconds"] / 60, self.target_hz))
        if cap["frames"] < 1:
            self.event("not starting: the free space is at or below the reserve")
            return EXIT_STORAGE
        if self.thermal is not None:
            self.thermal.event = self.event
            st = self.thermal.poll_once()
            self.event("temperature guard: {}".format(st["reason"]))
            if st["blocked"]:
                self.event("not starting: {}".format(st["reason"]))
                return EXIT_TEMPERATURE
            self.thermal.start()
        if self.sensors is not None:
            self.sensors.on_event = self.event
            self.sensors.start()
        self.event("laser: {}".format(
            "off (duty 0)" if self.laser_duty <= 0 else
            "duty {:g} %, {:g} us pulse {:g} us after each trigger; exposure {:g} us, gain {:g}".format(
                self.laser_duty, self.laser_pulse_us, self.laser_offset_us, self.exposure_us, self.gain)))
        self.hw.boost_on()
        if not self.hw.wait_camera(CAMERA_WAIT_S):
            self.event("the camera did not appear after the boost was enabled")
            return 2
        self._start_capture()
        if self.sensors is not None:
            p, t, age = self.sensors.snapshot()
            self.event("sensors at start: {}".format(format_fields(p, t, age)))
        t_start = self.clock()
        self._started_unix = t_start
        self._publish_state(t_start)
        next_status = t_start + self.status_interval
        next_storage = t_start + STORAGE_CHECK_S
        last_frame = t_start
        got_frame_since_start = False
        next_progress = t_start + self.progress_interval

        while not self.should_stop() and (self.count is None or self.written < self.count):
            frame = self.hw.read_frame(READ_TIMEOUT_S)
            now = self.clock()
            if frame is not None and (self.received % self.keep_every) != 0:
                self.received += 1                      # a frame between the ones kept: it only shows the camera is alive
                last_frame = now
                got_frame_since_start = True
                self.consecutive = 0
            elif frame is not None:
                self.received += 1
                pixels = y_plane(frame)
                ms = int((now % 1) * 1000)
                fname = "frame_{}_{:03d}ms_{:06d}.tiff".format(
                    time.strftime("%Y%m%dT%H%M%S", time.gmtime(now)), ms, self.written)
                p, t, age = self.sensors.snapshot(now) if self.sensors is not None else (None, None, None)
                desc = ("seq={};unix_ts={:.6f};rate_hz={:g};pixel_um={:g};laser_duty_pct={:g};laser_pulse_us={:g};laser_offset_us={:g};"
                        "exposure_us={:g};gain={:g};{};{}system_id={};orientation=rot180").format(
                    self.written, now, self.target_hz, PIXEL_UM, self.laser_duty, self.laser_pulse_us, self.laser_offset_us,
                    self.exposure_us, self.gain, format_fields(p, t, age), self.aux, self.system_id or "NA")
                self.write_frame(self.output_dir / fname, pixels, desc)
                try:
                    self.frame_bytes = os.path.getsize(self.output_dir / fname)
                except OSError:
                    pass
                self.written += 1
                self.rate.add(now)
                last_frame = now
                got_frame_since_start = True
                self.consecutive = 0
            else:
                limit = self.stall_s if got_frame_since_start else STARTUP_GRACE_S
                if now - last_frame > limit:
                    if self.consecutive >= self.max_recoveries:
                        self.event("aborting: {} recoveries in a row produced no frame".format(self.consecutive))
                        return 3
                    self._recover(now - last_frame)
                    last_frame = self.clock()
                    got_frame_since_start = False
            if self.thermal is not None and self.thermal.state.get("blocked"):
                self.event("temperature: {}; stopping after {} frames".format(self.thermal.state.get("reason"), self.written))
                return EXIT_TEMPERATURE
            if now >= next_storage:
                next_storage = now + STORAGE_CHECK_S
                self._free_bytes = self.disk_free(self.output_dir)
                # stop one check interval early, so the free space never goes below the reserve
                lookahead = int(self.frame_bytes * self.target_hz * STORAGE_CHECK_S)
                if self._free_bytes - lookahead <= self.min_free_bytes:
                    self.event("storage: {:.0f} MB free is within {:.0f} MB of the {:.0f} MB reserve after {} frames; "
                               "stopping".format(self._free_bytes / 2**20, lookahead / 2**20,
                                                 self.min_free_bytes / 2**20, self.written))
                    return EXIT_STORAGE
            if self.status_file and now >= next_status:
                self._publish_state(now)
                next_status = now + self.status_interval
            if now >= next_progress:
                self.out("{:6.0f} s  frames {:6d}  rate {:5.2f} Hz (target {:.2f})  recoveries {}".format(
                    now - t_start, self.written, self.rate.rate(), self.target_hz, self.recoveries))
                next_progress = now + self.progress_interval
        return 0

    def _shutdown(self):
        for step in ((self.thermal.stop if self.thermal is not None else (lambda: None)),
                     (self.sensors.stop if self.sensors is not None else (lambda: None)),
                     self.hw.stop_stream,
                     (lambda: None) if self.keep_triggers else self.hw.triggers_stop,
                     (lambda: None) if self.keep_triggers else self.hw.boost_off):
            try:
                step()
            except Exception as exc:
                self.out("shutdown step failed: {!r}".format(exc))


def default_exposure_us(laser_duty):
    """The exposure when none is asked for: the minimum with the laser on (the room light is rejected best), the old 10 ms without."""
    return EXPOSURE_MIN_US if laser_duty > 0 else EXPOSURE_DEFAULT_US


def apply_saved_settings(args, saved):
    """Fill the laser current, laser pulse width and gain that were not given on the command line from the saved settings (optics.py)."""
    if args.laser_duty is None:
        args.laser_duty = saved["laser_duty"]
    if args.laser_pulse_us is None:
        args.laser_pulse_us = saved["laser_pulse_us"]
    if args.gain is None:
        args.gain = saved["gain"]
    return args


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--device", default="/dev/video0")
    parser.add_argument("--output-dir", default=None,
                        help="default: <run start time>/ under the data store, /srv/canary/data "
                             "(~/canary-data if that does not exist)")
    parser.add_argument("--count", type=int, default=None,
                        help="stop after this many frames (default: run until Ctrl-C/SIGTERM)")
    parser.add_argument("--firmware", default=None,
                        help="PRU trigger firmware to load (default: the one for --rate in pru/camera_trigger/)")
    parser.add_argument("--remoteproc", default="remoteproc1")
    parser.add_argument("--no-load-firmware", action="store_true",
                        help="skip loading PRU firmware (assume it is already running)")
    parser.add_argument("--laser-duty", type=float, default=None,
                        help="laser peak-current setting as percent PWM duty (0 to %g; 0 = the laser stays off); the firmware pulses PLUS "
                             "each frame, the PWM sets the current. Default: the Config page's setting (60 when none is saved)" % LASER_MAX_DUTY_PERCENT)
    parser.add_argument("--laser-offset-us", type=float, default=LASER_OFFSET_US,
                        help="microseconds from the camera trigger's rising edge to the laser PLUS rising edge "
                             "(default %(default)g; resolution 0.04 us)")
    parser.add_argument("--laser-pulse-us", type=float, default=None,
                        help="laser PLUS width in microseconds (at most 100; resolution 0.04 us). Default: the Config page's setting (0.2 when none is saved)")
    parser.add_argument("--exposure-us", type=float, default=None,
                        help="camera exposure time in microseconds (the camera takes it in steps of 100 us, from 100 to "
                             "500000; the real exposure is about 1.7 times the value). Default: %g, the minimum, when the laser is "
                             "on (--laser-duty above 0), so the room light is rejected; %g otherwise" % (EXPOSURE_MIN_US, EXPOSURE_DEFAULT_US))
    parser.add_argument("--gain", type=int, default=None,
                        help="camera gain, 0 to 100; it raises the noise as well as the signal. Default: the Config page's setting (0 when none is saved)")
    parser.add_argument("--rate", type=float, default=5.0,
                        help="sampling rate in Hz: 5, 1, 0.5 or 0.1 (default 5); loads the matching PRU firmware")
    parser.add_argument("--keep-every", type=int, default=None,
                        help="write one frame in this many (default: from --rate, 5 at 0.1 Hz and 1 otherwise; 1 with "
                             "--firmware or --no-load-firmware)")
    parser.add_argument("--max-recoveries", type=int, default=3,
                        help="abort after this many consecutive recoveries without a frame (default 3)")
    parser.add_argument("--no-boost", action="store_true",
                        help="do not control the boost (camera supply always on)")
    parser.add_argument("--keep-triggers", action="store_true",
                        help="leave the PRU triggers running and the boost on at exit")
    parser.add_argument("--no-sensors", action="store_true",
                        help="do not read the pressure and temperature sensors (metadata shows NA)")
    parser.add_argument("--i2c-bus", default="/dev/i2c-2", help="I2C bus of the sensors (default /dev/i2c-2)")
    parser.add_argument("--sensor-interval", type=float, default=0.2,
                        help="seconds between sensor readings (default 0.2)")
    parser.add_argument("--system-id-file", default=SYSTEM_ID_FILE,
                        help="file holding the instrument's system ID (default {})".format(SYSTEM_ID_FILE))
    parser.add_argument("--min-free-mb", type=float, default=storage.DEFAULT_RESERVE_BYTES / 2**20,
                        help="stop (or do not start) when the free space reaches this many MB, so the system "
                             "keeps room for its own files (default {:.0f})".format(storage.DEFAULT_RESERVE_BYTES / 2**20))
    parser.add_argument("--thermal-conf", default=thermal.CONF,
                        help="the temperature guard's settings file (default {})".format(thermal.CONF))
    parser.add_argument("--no-thermal-guard", action="store_true",
                        help="do not limit sampling by the board temperature while docked (thermal.py; settings /etc/canary/thermal.conf)")
    parser.add_argument("--status-file", default=STATUS_FILE,
                        help="file the run's state is written to for the web interface (default {})".format(STATUS_FILE))
    parser.add_argument("--progress-interval", type=float, default=None,
                        help="seconds between progress lines (default 2 on a terminal, 10 otherwise)")
    args = parser.parse_args()
    apply_saved_settings(args, optics.load())
    if not 0.0 <= args.laser_duty <= LASER_MAX_DUTY_PERCENT:
        parser.error("--laser-duty must be between 0 and %g" % LASER_MAX_DUTY_PERCENT)
    if args.exposure_us is None:
        args.exposure_us = default_exposure_us(args.laser_duty)
    if not EXPOSURE_MIN_US <= args.exposure_us <= EXPOSURE_MAX_US:
        parser.error("--exposure-us must be between {} and {}".format(EXPOSURE_MIN_US, EXPOSURE_MAX_US))
    if not 0 <= args.gain <= GAIN_MAX:
        parser.error("--gain must be between 0 and {}".format(GAIN_MAX))
    args.exposure_us = round(args.exposure_us / 100.0) * 100  # the camera's step
    try:
        args.laser_offset_us, args.laser_pulse_us = check_laser_timing(args.laser_offset_us, args.laser_pulse_us)
    except ValueError as e:
        parser.error(str(e))
    keep = args.keep_every
    if args.firmware is None and not args.no_load_firmware:
        try:
            args.firmware = str(Pru().firmware_for_rate(args.rate))
            keep = keep or keep_every(args.rate)
        except ValueError as exc:
            parser.error(str(exc))
    keep = max(1, keep or 1)

    signal.signal(signal.SIGINT, _handle_stop_signal)
    signal.signal(signal.SIGTERM, _handle_stop_signal)

    if args.firmware is not None:
        # a copy of the firmware with the laser timing written in, always (so it does not depend on the defaults the firmware was built
        # with); load.sh copies it into /lib/firmware/pru under this name
        patched = Path(tempfile.gettempdir()) / "canary-fw" / "camera_trigger_laser.out"
        patch_laser_timing(args.firmware, patched, args.laser_offset_us, args.laser_pulse_us)
        args.firmware = str(patched)
    output_dir = Path(args.output_dir) if args.output_dir else (
        datastore.default_output_root() / time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
    interval = args.progress_interval if args.progress_interval else (2.0 if sys.stdout.isatty() else 10.0)

    try:
        lock = CameraLock("acquisition").acquire()
    except CameraBusy as exc:
        print(f"Cannot start: {exc}.")
        sys.exit(EXIT_CAMERA_BUSY)

    hw = Hardware(device=args.device, remoteproc=args.remoteproc, firmware=args.firmware,
                  use_boost=not args.no_boost, load_firmware=not args.no_load_firmware, exposure_us=args.exposure_us, gain=args.gain)
    print(f"Writing frames to {output_dir}")
    if args.count is None:
        print("Running until interrupted (Ctrl-C)...")
    t0 = time.time()
    sampler = bus = None
    if not args.no_sensors:
        try:
            sampler, bus = make_sampler(args.i2c_bus, args.sensor_interval)
        except OSError as exc:
            print(f"sensors unavailable ({exc}); metadata will show NA")
    system_id, why = read_system_id(args.system_id_file)
    if system_id is None:
        print(f"system ID unavailable ({why}); metadata will show NA")
    guard = None if args.no_thermal_guard else thermal.ThermalGuard(
        cfg=thermal.load_config(args.thermal_conf), cfg_source=lambda: thermal.load_config(args.thermal_conf, warn=lambda m: None))
    acq = Acquisition(hw, output_dir, count=args.count, rate_hz=args.rate, thermal=guard,
                      max_recoveries=args.max_recoveries, keep_triggers=args.keep_triggers,
                      progress_interval=interval, sensors=sampler, system_id=system_id, aux=auxdata.load(),
                      status_file=args.status_file, min_free_bytes=int(args.min_free_mb * 2**20), keep_every=keep,
                      laser_duty=args.laser_duty, laser_offset_us=args.laser_offset_us, laser_pulse_us=args.laser_pulse_us,
                      exposure_us=args.exposure_us, gain=args.gain)
    code = acq.run()
    if bus is not None:
        bus.close()
    lock.release()
    print(f"Captured {acq.written} frames in {time.time() - t0:.1f}s to {output_dir}")
    sys.exit(code)


if __name__ == "__main__":
    main()
