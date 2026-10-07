"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

What the web interface does, apart from speaking HTTP (issue #27).
"""
import threading

from camera_lock import CameraBusy
from web.branding import Branding


class CaptureInProgress(CameraBusy):
    """A capture requested from the page is already running."""


class WebApp:
    def __init__(self, collector, grabber, branding=None):
        self.collector = collector
        self.grabber = grabber
        self.branding = branding or Branding()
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

    def latest(self):
        """The latest Capture, or None."""
        return self._latest
