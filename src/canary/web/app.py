"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

What the web interface does, apart from speaking HTTP (issue #27).
"""
import sys
import threading
from datetime import datetime, timezone

import camera_lock
import clock
from camera_lock import CameraBusy
from web.branding import Branding


class CaptureInProgress(CameraBusy):
    """A capture requested from the page is already running."""


class WebApp:
    def __init__(self, collector, grabber, branding=None, clock_setter=clock.set_clock,
                 lock_path=camera_lock.LOCK_FILE, log=lambda m: print(m, file=sys.stderr, flush=True)):
        self.collector = collector
        self.grabber = grabber
        self.branding = branding or Branding()
        self.clock_setter = clock_setter
        self.lock_path = lock_path
        self.log = log
        self._capture_lock = threading.Lock()
        self._latest = None

    def status(self):
        return self.collector.collect()

    def capture(self):
        """Take an image and keep it as the latest; returns its metadata."""
        if not self._capture_lock.acquire(blocking=False):
            raise CaptureInProgress("a capture is already in progress")
        try:
            self._latest = self.grabber.grab()
            return self._latest.meta
        finally:
            self._capture_lock.release()

    def set_clock(self, unix_time, source="unknown"):
        """Set the system clock and the RTC (UTC). Refused while the camera is in use, because
        a jump in the time would break the frames' timestamps. Raises ValueError for an
        implausible time, clock.ClockError if the clock cannot be set, CameraBusy if busy."""
        t = clock.check_time(unix_time)
        if camera_lock.is_held(self.lock_path):
            holder = camera_lock.describe_holder(self.lock_path) or "another process"
            raise CameraBusy("the clock cannot be set while the camera is in use by {}".format(holder))
        result = self.clock_setter(t)
        self.log("clock set from {} to {} UTC (was {} UTC){}".format(
            source, _utc(result["system_after_unix"]), _utc(result["system_before_unix"]),
            "; RTC: " + result["rtc_error"] if result["rtc_error"] else "; RTC written"))
        return result

    def latest(self):
        """The latest Capture, or None."""
        return self._latest


def _utc(unix):
    return datetime.fromtimestamp(unix, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
