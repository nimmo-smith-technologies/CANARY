# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the in-file frame hash (acquisition.write_tiff_gray8) and the verifier
(tools/verify_frames.py). Run from src/canary: python3 -m unittest discover -s tests -v
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))

import acquisition  # noqa: E402
import verify_frames  # noqa: E402
from hardware import HEIGHT, WIDTH  # noqa: E402

DESC = "seq={};unix_ts=1700000000.250000;pressure_dbar=10.132;temperature_c=19.700;sensor_age_s=0.10;system_id=canary-9803a1b2c3d4"


def pixels(seed):
    return bytes((i * 7 + seed) % 256 for i in range(WIDTH * HEIGHT))


class FrameHashTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, seq, name=None):
        path = self.dir / (name or "frame_20231114T221320_250ms_{:06d}.tiff".format(seq))
        acquisition.write_tiff_gray8(path, pixels(seq), DESC.format(seq))
        return path

    def run_verifier(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = verify_frames.main([str(a) for a in args])
        return status, out.getvalue()

    def test_a_written_frame_verifies_and_carries_time_pressure_temperature_and_id(self):
        path = self.write(0)
        data = path.read_bytes()
        status, desc = verify_frames.check_frame(data)
        self.assertEqual(status, "OK")
        for part in ("seq=0", "unix_ts=1700000000.250000", "pressure_dbar=10.132",
                     "temperature_c=19.700", "system_id=canary-9803a1b2c3d4", ";sha256="):
            self.assertIn(part, desc)
        self.assertTrue(desc.endswith(acquisition.frame_digest(pixels(0), DESC.format(0))))

    def test_the_frame_is_still_a_plain_tiff_of_the_expected_size(self):
        path = self.write(0)
        size = path.stat().st_size
        self.assertLess(size, WIDTH * HEIGHT + 512)  # inside the capacity estimate
        pix, _ = verify_frames.parse_frame(path.read_bytes())
        self.assertEqual(pix, pixels(0))

    def test_the_tiff_resolution_tags_give_the_pixel_pitch(self):
        import struct
        path = self.dir / "res.tiff"
        acquisition.write_tiff_gray8(path, pixels(0), DESC.format(0))
        data = path.read_bytes()
        ifd = struct.unpack("<I", data[4:8])[0]
        tags = {}
        for i in range(struct.unpack("<H", data[ifd:ifd + 2])[0]):
            tag, typ, count, val = struct.unpack("<HHII", data[ifd + 2 + 12 * i:ifd + 14 + 12 * i])
            tags[tag] = (typ, val)
        for tag in (282, 283):
            num, den = struct.unpack("<II", data[tags[tag][1]:tags[tag][1] + 8])
            self.assertAlmostEqual(num / den, 1e4 / 3.0, places=1)                 # pixels per centimetre for 3 um pixels
        self.assertEqual(tags[296][1] & 0xFFFF, 3)                                    # ResolutionUnit: centimetre
        pix, _ = verify_frames.parse_frame(data)
        self.assertEqual(pix, pixels(0))                                              # still a valid frame

    def test_a_damaged_pixel_is_detected(self):
        path = self.write(0)
        data = bytearray(path.read_bytes())
        data[8 + 500_000] ^= 0x01
        self.assertEqual(verify_frames.check_frame(bytes(data))[0], "FAIL")

    def test_damage_to_the_time_pressure_or_id_is_detected(self):
        data = self.write(0).read_bytes()
        for old, new in ((b"unix_ts=1700000000", b"unix_ts=1700000001"),
                         (b"pressure_dbar=10.132", b"pressure_dbar=10.133"),
                         (b"system_id=canary-9803a1b2c3d4", b"system_id=canary-9803a1b2c3d5")):
            self.assertIn(old, data)
            self.assertEqual(verify_frames.check_frame(data.replace(old, new))[0], "FAIL", old)

    def test_a_frame_without_a_hash_is_reported_as_such(self):
        data = self.write(0).read_bytes()
        at = data.rfind(b";sha256=")
        # the field is the last thing in the description: blank it out, keeping the length and the NUL
        end = data.index(b"\x00", at)
        cut = data[:at] + b"x" * (end - at) + data[end:]
        self.assertEqual(verify_frames.check_frame(cut)[0], "NOHASH")

    def test_unreadable_files_raise_a_frame_error(self):
        for bad in (b"", b"not a tiff at all", self.write(0).read_bytes()[:100000]):
            with self.assertRaises(verify_frames.FrameError):
                verify_frames.check_frame(bad)

    def test_a_clean_folder_passes_and_prints_only_the_summary(self):
        for i in range(3):
            self.write(i)
        status, out = self.run_verifier(self.dir)
        self.assertEqual(status, 0)
        self.assertEqual(out.strip(), "3 frames: 3 verified, 0 damaged, 0 without a hash, 0 unreadable, 0 missing from the sequence")

    def test_verbose_lists_each_frame_with_its_metadata(self):
        self.write(0)
        _, out = self.run_verifier("-v", self.dir)
        self.assertIn("OK      frame_20231114T221320_250ms_000000.tiff  2023-11-14T22:13:20.250Z  10.132 dbar  19.700 C  canary-9803a1b2c3d4", out)

    def test_a_damaged_frame_gives_a_failing_status_and_is_named(self):
        for i in range(2):
            self.write(i)
        bad = self.dir / "frame_20231114T221320_250ms_000001.tiff"
        data = bytearray(bad.read_bytes())
        data[100] ^= 0xFF
        bad.write_bytes(bytes(data))
        status, out = self.run_verifier(self.dir)
        self.assertEqual(status, 1)
        self.assertIn("FAIL    frame_20231114T221320_250ms_000001.tiff", out)
        self.assertIn("1 damaged", out)

    def test_missing_sequence_numbers_are_reported_but_are_not_damage(self):
        for i in (0, 1, 4, 5):
            self.write(i)
        status, out = self.run_verifier(self.dir)
        self.assertEqual(status, 0)
        self.assertIn("2 missing sequence number(s): 2, 3", out)
        self.assertIn("2 missing from the sequence", out)

    def test_a_zip_download_is_checked_in_place(self):
        paths = [self.write(i) for i in range(3)]
        zpath = self.dir / "run.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in paths:
                z.write(p, "2023-11-14/" + p.name)
            z.writestr("2023-11-14/events.log", "started\n")
        status, out = self.run_verifier(zpath)
        self.assertEqual(status, 0)
        self.assertIn("3 frames: 3 verified", out)

    def test_a_parent_folder_is_searched_and_each_run_is_checked_for_gaps_on_its_own(self):
        for run, seqs in (("runA", (0, 1)), ("runB", (0, 2))):
            (self.dir / run).mkdir()
            for i in seqs:
                acquisition.write_tiff_gray8(self.dir / run / "frame_20231114T221320_250ms_{:06d}.tiff".format(i),
                                             pixels(i), DESC.format(i))
        status, out = self.run_verifier(self.dir)
        self.assertEqual(status, 0)
        self.assertIn("4 frames: 4 verified", out)
        self.assertIn("runB: 1 missing sequence number(s): 1", out)
        self.assertNotIn("runA:", out)

    def test_a_single_file_argument_works_and_an_empty_folder_says_so(self):
        p = self.write(0)
        self.assertIn("1 frames: 1 verified", self.run_verifier(p)[1])
        empty = self.dir / "empty"
        empty.mkdir()
        self.assertIn("no frames found", self.run_verifier(empty)[1])


if __name__ == "__main__":
    unittest.main()
