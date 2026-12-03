# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for auxdata.py: the station ID and note written into every image's metadata. Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import json
import os
import sys
import tempfile
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))

import auxdata


class AuxDataTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "settings.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_nothing_saved_gives_empty_fields_and_no_metadata(self):
        self.assertEqual(auxdata.load(self.path), {"station_id": "", "note": "", "refractive_index": 1.33, "path_length_mm": 50.0, "offset_mm": None})      # water, the 50 mm spine, no offset measured
        self.assertEqual(auxdata.metadata(dict(auxdata.load(self.path), refractive_index=None, path_length_mm=None)), "")

    def test_values_are_trimmed_saved_and_kept_with_the_other_settings(self):
        with open(self.path, "w") as f:
            json.dump({"optics": {"gain": 3}}, f)
        saved = {"station_id": "ST-07", "note": "dip 3", "refractive_index": 1.0, "path_length_mm": 12.5}
        self.assertEqual(auxdata.save({"station_id": " ST-07 ", "note": "dip 3", "refractive_index": 1, "path_length_mm": 12.5}, self.path), saved)
        self.assertEqual(auxdata.load(self.path), dict(saved, offset_mm=None))
        with open(self.path) as f:
            self.assertEqual(json.load(f)["optics"], {"gain": 3})

    def test_a_missing_field_is_empty(self):
        self.assertEqual(auxdata.validate({"station_id": "A"}), {"station_id": "A", "note": "", "refractive_index": 1.33, "path_length_mm": 50.0})

    def test_values_that_would_break_the_metadata_are_refused(self):
        for bad in ({"station_id": "a;b"}, {"station_id": "x" * 33}, {"note": "y" * 81}, {"note": "caf\u00e9"}, {"note": "a\nb"}, {"station_id": 5}):
            with self.assertRaises(ValueError, msg=bad):
                auxdata.validate(bad)
        self.assertEqual(auxdata.validate({"station_id": "x" * 32, "note": "y" * 80})["note"], "y" * 80)

    def test_a_saved_value_that_is_not_valid_is_empty(self):
        with open(self.path, "w") as f:
            json.dump({"aux": {"station_id": "a;b", "note": "fine"}}, f)
        self.assertEqual(auxdata.load(self.path), {"station_id": "", "note": "fine", "refractive_index": 1.33, "path_length_mm": 50.0, "offset_mm": None})

    def test_the_refractive_index_is_a_number_from_1_to_2(self):
        for bad in (0.99, 2.01, "1.33", True, None, float("nan")):
            with self.assertRaises(ValueError, msg=bad):
                auxdata.validate({"refractive_index": bad})
        for good, kept in ((1, 1.0), (2, 2.0), (1.3333333, 1.3333), (1.00, 1.0)):
            self.assertEqual(auxdata.validate({"refractive_index": good})["refractive_index"], kept)

    def test_a_saved_index_that_is_not_valid_is_the_default(self):
        with open(self.path, "w") as f:
            json.dump({"aux": {"refractive_index": 5, "note": "x"}}, f)
        self.assertEqual(auxdata.load(self.path)["refractive_index"], 1.33)

    def test_the_path_length_is_a_number_of_millimetres_from_1_to_200(self):
        for bad in (0.9, 200.1, "50", True, None, float("nan")):
            with self.assertRaises(ValueError, msg=bad):
                auxdata.validate({"path_length_mm": bad})
        for good, kept in ((50, 50.0), (25, 25.0), (12.5, 12.5), (1, 1.0), (200, 200.0), (37.456, 37.46)):
            self.assertEqual(auxdata.validate({"path_length_mm": good})["path_length_mm"], kept)
        self.assertEqual(auxdata.SPINES, (50.0, 25.0, 12.5))

    def test_a_saved_path_length_that_is_not_valid_is_the_default(self):
        with open(self.path, "w") as f:
            json.dump({"aux": {"path_length_mm": 500, "note": "x"}}, f)
        self.assertEqual(auxdata.load(self.path)["path_length_mm"], 50.0)

    def test_the_index_is_written_first_in_the_metadata(self):
        self.assertEqual(auxdata.metadata({"refractive_index": 1.33, "station_id": "ST-07", "note": ""}), "refractive_index=1.33;station_id=ST-07;")
        self.assertEqual(auxdata.metadata({"refractive_index": 1.33, "path_length_mm": 12.5, "station_id": "ST-07"}), "refractive_index=1.33;path_length_mm=12.5;station_id=ST-07;")
        self.assertEqual(auxdata.metadata({"refractive_index": 1.0}), "refractive_index=1;")

    def test_metadata_text_has_only_the_fields_that_are_set(self):
        self.assertEqual(auxdata.metadata({"station_id": "ST-07", "note": ""}), "station_id=ST-07;")
        self.assertEqual(auxdata.metadata({"station_id": "ST-07", "note": "dip 3"}), "station_id=ST-07;note=dip 3;")


if __name__ == "__main__":
    unittest.main()

    def test_the_offset_is_kept_apart_from_the_form_and_written_into_the_metadata(self):
        self.assertIsNone(auxdata.load_offset(self.path))
        rec = auxdata.save_offset(11.26, 1.234, "2026-12-03 10:00:00 UTC", 50.0, "two-position slit fit", self.path)
        self.assertEqual(rec["offset_mm"], 11.26)
        self.assertEqual(rec["err_mm"], 1.23)
        self.assertEqual(auxdata.load_offset(self.path)["time"], "2026-12-03 10:00:00 UTC")
        self.assertEqual(auxdata.load(self.path)["offset_mm"], 11.26)
        auxdata.save({"station_id": "A", "refractive_index": 1.0}, self.path)              # the Config page's Save leaves it alone
        self.assertEqual(auxdata.load(self.path)["offset_mm"], 11.26)
        self.assertIn("offset_mm=11.26;", auxdata.metadata(auxdata.load(self.path)))
        self.assertNotIn("offset_mm", auxdata.metadata(dict(auxdata.load(self.path), offset_mm=None)))
        auxdata.clear_offset(self.path)
        self.assertIsNone(auxdata.load(self.path)["offset_mm"])

    def test_an_offset_that_is_not_a_sensible_number_is_refused_or_ignored(self):
        for bad in (-1, 101, "7", None, True):
            with self.assertRaises(ValueError):
                auxdata.save_offset(bad, path=self.path)
        with open(self.path, "w") as f:
            json.dump({"offset": {"offset_mm": "far"}}, f)
        self.assertIsNone(auxdata.load(self.path)["offset_mm"])
