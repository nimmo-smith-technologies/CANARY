# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""The demo runs in src/data/demo that the data installer copies into a fresh board's store: valid run and file names (so the web
interface lists them), every frame intact (its SHA-256 matches, so nobody edited it), and the station ID the page shows. Run from
src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import unittest
from pathlib import Path

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

import datastore
import verify_frames

DEMO = Path(here).parents[1] / "data" / "demo"


class DemoDataTest(unittest.TestCase):
    def runs(self):
        return sorted(p for p in DEMO.iterdir() if p.is_dir())

    def test_there_are_two_runs_with_valid_names_and_files(self):
        runs = self.runs()
        self.assertEqual([p.name for p in runs], ["demo_whisker_47mm", "demo_whisker_7.25mm"])
        for run in runs:
            self.assertTrue(datastore.valid_run(run.name), run.name)
            names = sorted(p.name for p in run.iterdir())
            self.assertTrue(all(datastore.valid_file(n) for n in names), names)
            self.assertIn(datastore.EVENTS_NAME, names)

    def test_every_frame_is_intact_and_carries_the_demo_station_id(self):
        for run in self.runs():
            frames = sorted(run.glob("frame_*.tiff"))
            self.assertEqual(len(frames), 1, run.name)
            status, description = verify_frames.check_frame(frames[0].read_bytes())
            self.assertEqual(status, "OK", run.name)
            self.assertIn("seq=0;", description)
            scan = datastore.scan_run(run)
            self.assertEqual(scan["aux"], {"station_id": "Demo", "note": "cat's whisker", "refractive_index": 1.0, "path_length_mm": None, "offset_mm": None})   # recorded in air

    def test_the_installer_copies_them_once(self):
        text = (DEMO.parent / "install.sh").read_text()
        self.assertIn('"$DIR"/demo/*/', text)
        self.assertIn("demo-data-installed", text)


if __name__ == "__main__":
    unittest.main()
