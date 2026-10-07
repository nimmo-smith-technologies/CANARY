"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Exclusive ownership of the camera, the PRU triggers and the camera boost (issue
#27). The acquisition loop and the web interface's capture button both drive
them, and two processes doing so would corrupt each other's frames (and
`Camera.free()` kills any other process using the camera), so whichever starts
first holds the lock and the other is told it is busy.

The lock is an flock(2) on a file in /run/lock, so it is released by the kernel
when the holder exits or crashes. The holder writes a short description of
itself into the file for the message the other side shows.
"""
import fcntl
import os
from pathlib import Path

LOCK_FILE = "/run/lock/canary-camera.lock"


class CameraBusy(Exception):
    """Another process holds the camera."""


class CameraLock:
    def __init__(self, holder, path=LOCK_FILE):
        self.holder = holder
        self.path = str(path)
        self._fd = None

    def acquire(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise CameraBusy("the camera is in use by {}".format(describe_holder(self.path) or "another process"))
        os.ftruncate(fd, 0)
        os.write(fd, "{} (pid {})\n".format(self.holder, os.getpid()).encode())
        self._fd = fd
        return self

    def release(self):
        if self._fd is not None:
            os.close(self._fd)  # closing drops the flock
            self._fd = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()


def is_held(path=LOCK_FILE):
    """True if some process currently holds the lock."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def describe_holder(path=LOCK_FILE):
    """What the holder wrote, or None."""
    try:
        text = Path(path).read_text().strip()
    except OSError:
        return None
    return text or None
