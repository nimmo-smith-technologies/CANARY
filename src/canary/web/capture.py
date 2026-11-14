"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The web interface's "capture an image" button (issue #27): take the camera lock,
power the camera, start the PRU trigger, read one triggered frame, and put
everything back as it was.

Only the camera supply (the 5 V boost) and the camera FSIN trigger are used. The
laser's 9 V boost is never enabled here, so the image is not illuminated by the
laser; that stays held until the laser safety precautions are in place (#11).
"""
import time

from camera_lock import LOCK_FILE, CameraLock
from hardware import BOOST_OFF_SETTLE_S, HEIGHT, PIXEL_UM, WIDTH, Hardware, y_plane
from identity import read_system_id
from web.png import encode_gray8

CAMERA_WAIT_S = 30
FRAME_TIMEOUT_S = 10


class CaptureError(Exception):
    """The capture failed after the camera was obtained."""


class Capture:
    def __init__(self, png, meta, pixels=None):
        self.png = png
        self.meta = meta
        self.pixels = pixels  # the 8-bit frame, WIDTH x HEIGHT bytes (the preview reconstructs from it)


class BoostSettle:
    """When the camera boost was last switched off, shared by everything that powers the camera (a capture, the live
    preview): the boost needs BOOST_OFF_SETTLE_S with its supply off before it is switched on again."""

    def __init__(self, clock=time.time, sleep=time.sleep):
        self.clock = clock
        self.sleep = sleep
        self._off = None

    def wait(self):
        if self._off is not None:
            left = BOOST_OFF_SETTLE_S - (self.clock() - self._off)
            if left > 0:
                self.sleep(left)

    def mark(self):
        self._off = self.clock()


class FrameGrabber:
    def __init__(self, hw_factory=Hardware, sensor_reader=None, system_id_reader=read_system_id,
                 lock_path=LOCK_FILE, clock=time.time, sleep=time.sleep, discard=1, settle=None):
        self.hw_factory = hw_factory
        self.sensor_reader = sensor_reader
        self.system_id_reader = system_id_reader
        self.lock_path = lock_path
        self.clock = clock
        self.sleep = sleep
        self.discard = discard  # frames dropped after the stream starts, in case the first is stale
        self.settle = settle or BoostSettle(clock, sleep)

    def grab(self):
        """A Capture, or raises camera_lock.CameraBusy / CaptureError."""
        with CameraLock("web capture", self.lock_path):
            hw = self.hw_factory()
            frame = None
            try:
                self.settle.wait()
                hw.boost_on()
                if not hw.wait_camera(CAMERA_WAIT_S):
                    raise CaptureError("the camera did not appear after its supply was enabled")
                hw.camera_setup()
                hw.triggers_start()
                hw.start_stream()
                for _ in range(self.discard + 1):
                    frame = hw.read_frame(FRAME_TIMEOUT_S)
                    if frame is None:
                        raise CaptureError("no frame arrived within {} s".format(FRAME_TIMEOUT_S))
            finally:
                for step in (hw.stop_stream, hw.triggers_stop, hw.boost_off):
                    try:
                        step()
                    except Exception:
                        pass
                self.settle.mark()
            taken = self.clock()
            p = t = None
            if self.sensor_reader is not None:
                try:
                    p, t = self.sensor_reader.read()
                except Exception:
                    pass
        sid, _ = self.system_id_reader()
        fmt = lambda v, f: "NA" if v is None else f % v
        description = "unix_ts={:.6f};pixel_um={:g};pressure_dbar={};temperature_c={};system_id={};orientation=rot180;source=web_capture".format(
            taken, PIXEL_UM, fmt(p, "%.3f"), fmt(t, "%.3f"), sid or "NA")
        meta = {"captured_unix": taken,
                "captured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(taken)),
                "system_id": sid, "pressure_dbar": p, "temperature_c": t,
                "width": WIDTH, "height": HEIGHT, "pixel_um": PIXEL_UM, "laser": "not enabled"}
        pixels = y_plane(frame)
        return Capture(encode_gray8(WIDTH, HEIGHT, pixels, description=description, pixel_um=PIXEL_UM), meta, pixels)
