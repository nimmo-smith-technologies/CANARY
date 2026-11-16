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
        self.assertEqual(auxdata.load(self.path), {"station_id": "", "note": "", "refractive_index": 1.33})      # the index defaults to water
        self.assertEqual(auxdata.metadata(dict(auxdata.load(self.path), refractive_index=None)), "")

    def test_values_are_trimmed_saved_and_kept_with_the_other_settings(self):
        with open(self.path, "w") as f:
            json.dump({"optics": {"gain": 3}}, f)
        saved = {"station_id": "ST-07", "note": "dip 3", "refractive_index": 1.0}
        self.assertEqual(auxdata.save({"station_id": " ST-07 ", "note": "dip 3", "refractive_index": 1}, self.path), saved)
        self.assertEqual(auxdata.load(self.path), saved)
        with open(self.path) as f:
            self.assertEqual(json.load(f)["optics"], {"gain": 3})

    def test_a_missing_field_is_empty(self):
        self.assertEqual(auxdata.validate({"station_id": "A"}), {"station_id": "A", "note": "", "refractive_index": 1.33})

    def test_values_that_would_break_the_metadata_are_refused(self):
        for bad in ({"station_id": "a;b"}, {"station_id": "x" * 33}, {"note": "y" * 81}, {"note": "caf\u00e9"}, {"note": "a\nb"}, {"station_id": 5}):
            with self.assertRaises(ValueError, msg=bad):
                auxdata.validate(bad)
        self.assertEqual(auxdata.validate({"station_id": "x" * 32, "note": "y" * 80})["note"], "y" * 80)

    def test_a_saved_value_that_is_not_valid_is_empty(self):
        with open(self.path, "w") as f:
            json.dump({"aux": {"station_id": "a;b", "note": "fine"}}, f)
        self.assertEqual(auxdata.load(self.path), {"station_id": "", "note": "fine", "refractive_index": 1.33})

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

    def test_the_index_is_written_first_in_the_metadata(self):
        self.assertEqual(auxdata.metadata({"refractive_index": 1.33, "station_id": "ST-07", "note": ""}), "refractive_index=1.33;station_id=ST-07;")
        self.assertEqual(auxdata.metadata({"refractive_index": 1.0}), "refractive_index=1;")

    def test_metadata_text_has_only_the_fields_that_are_set(self):
        self.assertEqual(auxdata.metadata({"station_id": "ST-07", "note": ""}), "station_id=ST-07;")
        self.assertEqual(auxdata.metadata({"station_id": "ST-07", "note": "dip 3"}), "station_id=ST-07;note=dip 3;")


if __name__ == "__main__":
    unittest.main()
