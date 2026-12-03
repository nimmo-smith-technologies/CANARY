"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import datastore  # noqa: E402


def frame(seq, stamp="20261007T180143", ms=357):
    return "frame_{}_{:03d}ms_{:06d}.tiff".format(stamp, ms, seq)


class DatastoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make_run(self, name, n=5, size=100, events=True, start="20261007T180143"):
        d = self.root / name
        d.mkdir()
        for i in range(n):
            (d / frame(i, start, 100 + i)).write_bytes(b"x" * size)
        if events:
            (d / "events.log").write_text("start\n")
        return d

    def test_run_and_file_names_are_validated(self):
        for ok in ("20261007T180143", "acq_test-1.2"):
            self.assertTrue(datastore.valid_run(ok), ok)
        for bad in ("", ".", "..", "../x", "a/b", "a b", "-x", "x" * 65, ".hidden"):
            self.assertFalse(datastore.valid_run(bad), bad)
        self.assertTrue(datastore.valid_file("events.log"))
        self.assertTrue(datastore.valid_file(frame(3)))
        for bad in ("notes.txt", "frame_x.tiff", "../events.log", "events.log.bak", frame(3) + ".exe"):
            self.assertFalse(datastore.valid_file(bad), bad)

    def test_scan_counts_frames_bytes_and_times(self):
        self.make_run("r1", n=5, size=100)
        s = datastore.scan_run(self.root / "r1")
        self.assertEqual((s["frames"], s["events"]), (5, True))
        self.assertEqual(s["bytes"], 500 + len("start\n"))
        self.assertEqual(s["first_utc"], "2026-10-07T18:01:43.100Z")
        self.assertEqual(s["last_utc"], "2026-10-07T18:01:43.104Z")

    def test_a_run_reports_the_station_id_and_note_its_frames_carry(self):
        import acquisition
        from hardware import HEIGHT, WIDTH
        d = self.root / "r_aux"
        d.mkdir()
        for i in range(2):                       # real frames: the description is read from the TIFF's own tag
            acquisition.write_tiff_gray8(d / frame(i), bytes(WIDTH * HEIGHT),
                                         "seq={};refractive_index=1.33;path_length_mm=25;station_id=ST-07;note=dip 3;system_id=canary-22e5".format(i))
        self.assertEqual(datastore.scan_run(d)["aux"], {"station_id": "ST-07", "note": "dip 3", "refractive_index": 1.33, "path_length_mm": 25.0, "offset_mm": None})
        d2 = self.root / "r_plain"
        d2.mkdir()
        acquisition.write_tiff_gray8(d2 / frame(0), bytes(WIDTH * HEIGHT), "seq=0;system_id=canary-22e5")
        self.assertEqual(datastore.scan_run(d2)["aux"], {"station_id": "", "note": "", "refractive_index": None, "path_length_mm": None, "offset_mm": None})     # frames from before the index
        self.make_run("r_fake", n=2)             # files that are not TIFFs, and a run with no frames
        self.assertEqual(datastore.scan_run(self.root / "r_fake")["aux"], {"station_id": "", "note": "", "refractive_index": None, "path_length_mm": None, "offset_mm": None})
        d3 = self.root / "r_empty"
        d3.mkdir()
        self.assertEqual(datastore.scan_run(d3)["aux"], {"station_id": "", "note": "", "refractive_index": None, "path_length_mm": None, "offset_mm": None})

    def test_a_frame_reports_its_external_pressure_and_temperature(self):
        import acquisition
        from hardware import HEIGHT, WIDTH
        d = self.root / "r_sens"
        d.mkdir()
        for i, desc in enumerate(("seq=0;pressure_dbar=10.099;temperature_c=20.679;sensor_age_s=0.22;system_id=x",
                                  "seq=1;pressure_dbar=NA;temperature_c=11.700;sensor_age_s=NA;system_id=x",
                                  "seq=2;system_id=x")):
            acquisition.write_tiff_gray8(d / frame(i), bytes(WIDTH * HEIGHT), desc)
        self.assertEqual(datastore.frame_sensors(d / frame(0)), {"pressure_dbar": 10.099, "temperature_c": 20.679})
        self.assertEqual(datastore.frame_sensors(d / frame(1)), {"temperature_c": 11.7})        # NA: left out
        self.assertEqual(datastore.frame_sensors(d / frame(2)), {})                              # a frame that carries none
        self.assertEqual(datastore.frame_sensors(d / "missing.tiff"), {})
        fields = datastore.frame_fields(d / frame(2))                                              # all the pairs, as text
        self.assertEqual((fields["seq"], fields["system_id"], "sha256" in fields), ("2", "x", True))
        self.assertEqual(datastore.frame_fields(d / "missing.tiff"), {})

    def test_files_that_are_not_frames_or_events_are_not_counted(self):
        d = self.make_run("r1", n=2, events=False)
        (d / "notes.txt").write_text("private")
        (d / "frame_bad.tiff").write_bytes(b"x")
        s = datastore.scan_run(d)
        self.assertEqual((s["frames"], s["events"], s["bytes"]), (2, False, 200))

    def test_downloads_list_events_first_then_frames_in_order_and_can_be_limited(self):
        self.make_run("r1", n=6)
        names = [p.name for p in datastore.run_files(self.root, "r1")]
        self.assertEqual(names[0], "events.log")
        self.assertEqual(names[1:], sorted(names[1:]))
        self.assertEqual(len(names), 7)
        part = [p.name for p in datastore.run_files(self.root, "r1", first=2, last=3)]
        self.assertEqual(part, ["events.log", frame(2, ms=102), frame(3, ms=103)])

    def test_a_missing_or_invalid_run_is_not_found(self):
        for run in ("nope", "../etc", "a/b"):
            with self.assertRaises(FileNotFoundError):
                datastore.run_files(self.root, run)

    def test_a_single_file_is_found_only_by_valid_names(self):
        d = self.make_run("r1", n=1)
        (d / "secret.txt").write_text("x")
        self.assertEqual(datastore.run_file(self.root, "r1", "events.log"), d / "events.log")
        for run, name in (("r1", "secret.txt"), ("r1", "../r1/events.log"), ("..", "events.log"), ("r1", frame(9))):
            with self.assertRaises(FileNotFoundError):
                datastore.run_file(self.root, run, name)

    def test_symlinks_are_never_listed_counted_or_served(self):
        d = self.make_run("r1", n=1, events=False)
        outside = self.root.parent / "outside.tiff"
        outside.write_bytes(b"secret")
        try:
            (d / frame(7)).symlink_to(outside)
            (self.root / "linked").symlink_to(d)
            self.assertEqual(datastore.scan_run(d)["frames"], 1)  # the link is not counted
            self.assertEqual([p.name for p in datastore.run_files(self.root, "r1")], [frame(0, ms=100)])
            with self.assertRaises(FileNotFoundError):
                datastore.run_file(self.root, "r1", frame(7))
            with self.assertRaises(FileNotFoundError):
                datastore.run_file(self.root, "linked", frame(0, ms=100))
            with self.assertRaises(FileNotFoundError):
                datastore.run_files(self.root, "linked")
            self.assertEqual([r["name"] for r in datastore.RunIndex(self.root).runs()], ["r1"])
        finally:
            outside.unlink(missing_ok=True)

    def test_a_run_is_deleted_with_its_directory_and_the_count_is_reported(self):
        d = self.make_run("r1", n=4, size=100)
        other = self.make_run("r2", n=1)
        out = datastore.delete_run(self.root, "r1")
        self.assertEqual(out, {"frames": 4, "bytes": 400 + len("start\n")})
        self.assertFalse(d.exists())
        self.assertTrue(other.exists())  # nothing else is touched

    def test_a_run_holding_anything_else_is_refused_and_nothing_is_deleted(self):
        d = self.make_run("r1", n=3)
        (d / "notes.txt").write_text("not data")
        with self.assertRaises(datastore.NotDataError):
            datastore.delete_run(self.root, "r1")
        self.assertEqual(len(list(d.iterdir())), 5)  # every file is still there

    def test_a_subdirectory_or_a_symlink_inside_a_run_is_refused(self):
        d = self.make_run("r1", n=2)
        (d / "sub").mkdir()
        with self.assertRaises(datastore.NotDataError):
            datastore.delete_run(self.root, "r1")
        (d / "sub").rmdir()
        outside = self.root.parent / "outside-keep.txt"
        outside.write_text("keep")
        try:
            (d / frame(9, ms=900)).symlink_to(outside)
            with self.assertRaises(datastore.NotDataError):
                datastore.delete_run(self.root, "r1")
            self.assertEqual(outside.read_text(), "keep")  # the link's target is never touched
        finally:
            outside.unlink(missing_ok=True)

    def test_the_dates_of_the_runs_are_listed_with_their_counts(self):
        self.make_run("20261130T000000", n=1)
        self.make_run("20261130T235959", n=1)
        self.make_run("20261201T120000", n=1)
        self.make_run("bench", n=1, start="20261105T010101")                       # not named by a time: its first frame says
        (self.root / "empty").mkdir()                                              # no known start: not listed
        self.assertEqual(datastore.run_dates(self.root), [{"date": "2026-11-05", "runs": 1}, {"date": "2026-11-30", "runs": 2}, {"date": "2026-12-01", "runs": 1}])

    def test_runs_between_two_dates_are_deleted_both_days_included(self):
        old = self.make_run("20261129T235959", n=2)
        first = self.make_run("20261130T000000", n=3, size=10)
        last = self.make_run("20261201T235959", n=1, size=10)
        after = self.make_run("20261202T000000", n=1)
        named = self.make_run("bench", n=2, start="20261130T010101")
        out = datastore.delete_runs_between(self.root, "2026-11-30", "2026-12-01", dry_run=True)
        self.assertEqual((out["runs"], out["frames"], out["left"]), (3, 6, []))     # counted only
        self.assertTrue(all(d.exists() for d in (old, first, last, after, named)))
        out = datastore.delete_runs_between(self.root, "2026-11-30", "2026-12-01")
        self.assertEqual((out["runs"], out["frames"], out["from"], out["to"]), (3, 6, "2026-11-30", "2026-12-01"))
        self.assertEqual(out["bytes"], 3 * 10 + 6 + 10 + 6 + 2 * 100 + 6)
        self.assertEqual([d.exists() for d in (old, first, last, after, named)], [True, False, False, True, False])
        one = self.make_run("20261205T120000", n=1)
        self.assertEqual(datastore.delete_runs_between(self.root, "2026-12-05", "2026-12-05")["runs"], 1)      # the same day twice: that day
        self.assertFalse(one.exists())

    def test_a_run_with_other_files_or_no_known_start_is_left_alone(self):
        keep = self.make_run("20261201T120000", n=2)
        (keep / "notes.txt").write_text("not data")
        gone = self.make_run("20261201T130000", n=1)
        (self.root / "empty").mkdir()                                               # no frames and no time in its name
        out = datastore.delete_runs_between(self.root, "2026-12-01", "2026-12-01")
        self.assertEqual(out["runs"], 1)
        self.assertEqual(len(out["left"]), 2)
        self.assertTrue(keep.exists() and not gone.exists() and (self.root / "empty").exists())

    def test_a_bad_date_or_an_end_before_the_start_is_refused_and_nothing_is_deleted(self):
        d = self.make_run("20261201T120000", n=1)
        for bad in (None, "", "2026-13-01", "2026-1-1", "01/12/2026", "2026-12-01T00:00:00", 20261201, "2026-12-01; rm -rf /"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                datastore.delete_runs_between(self.root, bad, "2026-12-01")
            with self.assertRaises(ValueError, msg=repr(bad)):
                datastore.delete_runs_between(self.root, "2026-12-01", bad)
        with self.assertRaises(ValueError):
            datastore.delete_runs_between(self.root, "2026-12-02", "2026-12-01")
        self.assertTrue(d.exists())

    def test_deleting_an_invalid_missing_or_linked_run_is_not_found(self):
        d = self.make_run("r1", n=1)
        (self.root / "linked").symlink_to(d)
        for run in ("nope", "../r1", "a/b", "", "linked"):
            with self.assertRaises(FileNotFoundError, msg=run):
                datastore.delete_run(self.root, run)
        self.assertTrue(d.exists())

    def test_the_index_lists_runs_newest_first_and_marks_the_active_one(self):
        self.make_run("20261007T100000", n=2)
        self.make_run("20261007T180000", n=3)
        (self.root / "not a run").mkdir()
        (self.root / "file.txt").write_text("x")
        runs = datastore.RunIndex(self.root).runs(active="20261007T180000")
        self.assertEqual([r["name"] for r in runs], ["20261007T180000", "20261007T100000"])
        self.assertEqual([r["active"] for r in runs], [True, False])
        self.assertEqual(runs[0]["frames"], 3)

    def test_a_finished_run_is_not_rescanned_until_it_changes_but_the_active_one_is_refreshed(self):
        d = self.make_run("r1", n=2)
        t = [0.0]
        idx = datastore.RunIndex(self.root, clock=lambda: t[0])
        self.assertEqual(idx.runs()[0]["frames"], 2)
        (d / frame(9, ms=900)).write_bytes(b"x")
        os.utime(d, ns=(os.stat(d).st_atime_ns, os.stat(d).st_mtime_ns + 10**9))  # the directory changed
        self.assertEqual(idx.runs()[0]["frames"], 3)  # noticed: its mtime moved
        (d / frame(10, ms=901)).write_bytes(b"x")
        self.assertEqual(idx.runs(active="r1")[0]["frames"], 4)  # an active run is always checked at first sight
        (d / frame(11, ms=902)).write_bytes(b"x")
        os.utime(d, ns=(os.stat(d).st_atime_ns, os.stat(d).st_mtime_ns + 2 * 10**9))
        t[0] += 10.0
        self.assertEqual(idx.runs(active="r1")[0]["frames"], 5)  # and again once the rescan interval has passed

    def test_removed_runs_drop_out_and_a_missing_root_gives_no_runs(self):
        self.make_run("r1")
        idx = datastore.RunIndex(self.root)
        self.assertEqual(len(idx.runs()), 1)
        for p in (self.root / "r1").iterdir():
            p.unlink()
        (self.root / "r1").rmdir()
        self.assertEqual(idx.runs(), [])
        self.assertEqual(datastore.RunIndex(self.root / "missing").runs(), [])

    def test_the_default_output_root_falls_back_to_the_home_directory(self):
        home = self.root / "home"
        # /srv/canary/data does not exist on a development machine
        if not Path(datastore.DATA_ROOT).is_dir():
            self.assertEqual(datastore.default_output_root(home), home / "canary-data")


if __name__ == "__main__":
    unittest.main()
