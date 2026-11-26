# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for tools/health_log.py: the line format, finding the USB dongle and counting kernel log lines. Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))
import health_log  # noqa: E402


class HealthLogTests(unittest.TestCase):
    def test_a_line_has_every_field_and_NA_for_what_could_not_be_read(self):
        line = health_log.format_line("2026-11-15T09:32:43Z", 47922, 1, 0, "1.46", 16735, 3520.4, 1100, 2)
        self.assertEqual(line, "2026-11-15T09:32:43Z cpu_mC=47922 dongle=1 faults=0 load=1.46 free_MB=16735 battery_mV=3520 dock=1100 dongle_drops=2 rtc_mC=NA ext_mC=NA")
        line = health_log.format_line("2026-11-15T09:32:43Z", 47922, 1, 0, "1.46", 16735, 3520.4, 1100, 2, 33250, 22380)
        self.assertTrue(line.endswith("rtc_mC=33250 ext_mC=22380"))
        line = health_log.format_line("2026-11-15T09:32:43Z", None, 0, None, None, 5, None, None, None)
        self.assertEqual(line, "2026-11-15T09:32:43Z cpu_mC=NA dongle=0 faults=NA load=NA free_MB=5 battery_mV=NA dock=NA dongle_drops=NA rtc_mC=NA ext_mC=NA")

    def test_the_rtc_temperature_is_decoded_to_millidegrees_and_a_failure_is_none(self):
        class Bus:
            def __init__(self, path):
                pass

            def transfer(self, addr, write=b"", read=0):
                return bytes([0xFF, 0xC0])      # -1 + 0.75

            def close(self):
                pass

        self.assertEqual(health_log.read_rtc_mc(Bus), -250)

        def broken(path):
            raise OSError("no bus")

        self.assertIsNone(health_log.read_rtc_mc(broken))
        self.assertIsNone(health_log.read_ext_mc(broken, lock_path="/no/such/lock"))

    def test_the_dongle_is_found_by_its_ids_and_its_port_name_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            for port, vid, pid in (("1-1", "0bda", "8179"), ("2-1", "0c45", "6366")):
                d = Path(tmp) / port
                d.mkdir()
                (d / "idVendor").write_text(vid + "\n")
                (d / "idProduct").write_text(pid + "\n")
            (Path(tmp) / "usb1").mkdir()                                  # a root hub has no ids here: skipped
            self.assertEqual(health_log.find_usb("0bda:8179", tmp), "1-1")
            self.assertEqual(health_log.find_usb("0c45:6366", tmp), "2-1")
            self.assertIsNone(health_log.find_usb("1234:5678", tmp))
        self.assertIsNone(health_log.find_usb("0bda:8179", "/no/such/dir"))

    def test_kernel_count_counts_matching_lines_and_tells_none_from_a_failure(self):
        def fake(code, out):
            return lambda *a, **k: types.SimpleNamespace(returncode=code, stdout=out)
        self.assertEqual(health_log.kernel_count("x", fake(0, "a\nb\n\n")), 2)
        self.assertEqual(health_log.kernel_count("x", fake(1, "")), 0)         # journalctl -g with no match
        self.assertIsNone(health_log.kernel_count("x", fake(2, "")))           # the journal could not be read

        def missing(*a, **k):
            raise FileNotFoundError("journalctl")
        self.assertIsNone(health_log.kernel_count("x", missing))


if __name__ == "__main__":
    unittest.main()
