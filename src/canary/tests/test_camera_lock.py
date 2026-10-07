"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_lock  # noqa: E402


class CameraLockTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "camera.lock"

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_free_lock_can_be_taken_and_released(self):
        self.assertFalse(camera_lock.is_held(self.path))
        lock = camera_lock.CameraLock("test", self.path).acquire()
        self.assertTrue(camera_lock.is_held(self.path))
        lock.release()
        self.assertFalse(camera_lock.is_held(self.path))

    def test_a_second_taker_is_refused_and_told_who_holds_it(self):
        with camera_lock.CameraLock("acquisition", self.path):
            with self.assertRaises(camera_lock.CameraBusy) as ctx:
                camera_lock.CameraLock("web capture", self.path).acquire()
        self.assertIn("acquisition (pid {})".format(os.getpid()), str(ctx.exception))

    def test_it_can_be_taken_again_after_release(self):
        with camera_lock.CameraLock("one", self.path):
            pass
        with camera_lock.CameraLock("two", self.path):
            self.assertIn("two", camera_lock.describe_holder(self.path))

    def test_a_crashed_holder_does_not_leave_the_lock_held(self):
        code = ("import sys; sys.path.insert(0, %r); import camera_lock, os; "
                "camera_lock.CameraLock('child', %r).acquire(); os._exit(1)"
                % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), str(self.path)))
        subprocess.run([sys.executable, "-c", code])
        self.assertFalse(camera_lock.is_held(self.path))
        with camera_lock.CameraLock("after", self.path):
            pass

    def test_a_lock_held_in_another_process_is_seen(self):
        code = ("import sys, time; sys.path.insert(0, %r); import camera_lock; "
                "camera_lock.CameraLock('child', %r).acquire(); print('held', flush=True); time.sleep(30)"
                % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), str(self.path)))
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), "held")
            self.assertTrue(camera_lock.is_held(self.path))
            with self.assertRaises(camera_lock.CameraBusy) as ctx:
                camera_lock.CameraLock("me", self.path).acquire()
            self.assertIn("child (pid {})".format(child.pid), str(ctx.exception))
        finally:
            child.kill()
            child.wait()
        self.assertFalse(camera_lock.is_held(self.path))


if __name__ == "__main__":
    unittest.main()
