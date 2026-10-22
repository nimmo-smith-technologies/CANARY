"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import storage  # noqa: E402
from hardware import HEIGHT, WIDTH  # noqa: E402

GB = 10 ** 9


class StorageTests(unittest.TestCase):
    def test_the_frame_estimate_covers_a_real_frame(self):
        # a real frame measured on the board: the pixels plus 268 bytes of TIFF header and metadata (1,024,268 bytes at the old 1280 x 800)
        real = WIDTH * HEIGHT + 268
        self.assertGreaterEqual(storage.FRAME_BYTES_ESTIMATE, real)
        self.assertLess(storage.FRAME_BYTES_ESTIMATE, real + 1000)

    def test_usable_space_is_what_is_above_the_reserve(self):
        self.assertEqual(storage.usable_bytes(5 * GB, 1 * GB), 4 * GB)
        self.assertEqual(storage.usable_bytes(1 * GB, 1 * GB), 0)
        self.assertEqual(storage.usable_bytes(0.5 * GB, 1 * GB), 0)  # never negative

    def test_frames_that_fit(self):
        self.assertEqual(storage.frames_that_fit(2_000_000, 1_000_000, 100_000), 10)
        self.assertEqual(storage.frames_that_fit(1_000_099, 1_000_000, 100_000), 0)  # not a whole frame

    def test_run_time_is_frames_over_rate(self):
        self.assertEqual(storage.seconds_at_rate(100, 5.0), 20.0)
        self.assertEqual(storage.seconds_at_rate(100, 0.1), 1000.0)
        self.assertEqual(storage.seconds_at_rate(0, 5.0), 0.0)
        self.assertEqual(storage.seconds_at_rate(100, 0), 0.0)

    def test_the_boards_numbers_give_about_70_minutes_at_5_hz(self):
        # 20.27 GB free on 2026-10-07, default reserve (62.5 minutes at the old 1280 x 800 frame size; the frames are now 1280 x 720)
        c = storage.capacity(20_272_590_848, storage.DEFAULT_RESERVE_BYTES)
        self.assertEqual(c["frames"], 20_820)
        self.assertAlmostEqual(c["seconds"] / 60, 69.4, delta=0.01)
        self.assertEqual([r["hz"] for r in c["rates"]], [5.0, 1.0, 0.5, 0.1])
        self.assertAlmostEqual(c["rates"][1]["seconds"] / 3600, 5.8, places=1)   # 1 Hz
        self.assertAlmostEqual(c["rates"][3]["seconds"] / 3600, 57.8, places=0)  # 0.1 Hz

    def test_a_full_disk_holds_nothing(self):
        c = storage.capacity(storage.DEFAULT_RESERVE_BYTES, storage.DEFAULT_RESERVE_BYTES)
        self.assertEqual((c["frames"], c["seconds"], c["usable_bytes"]), (0, 0.0, 0))
        self.assertTrue(all(r["seconds"] == 0.0 for r in c["rates"]))


if __name__ == "__main__":
    unittest.main()
