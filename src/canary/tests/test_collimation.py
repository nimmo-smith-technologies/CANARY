# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for collimation.py: the target positions of the flange trough, and the beam and screw advice from slit pitches made with the physical model."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import collimation as col  # noqa: E402


def measured(spacing, labels, offset_mm, s_t=2.03, err=1e-4):
    """Pitches of the target at `labels` for a fibre `offset_mm` inside the focal point (negative: beyond it): the apparent source is f^2 / offset in front of the lens."""
    pos = {p["label"]: p for p in col.positions(spacing)}
    far = max(pos.values(), key=lambda p: p["z_mm"])
    z_lens = far["z_mm"] + far["lens_mm"]             # the lens's distance from the sensor
    zs = z_lens + (col.F_EFF_MM ** 2 / offset_mm if offset_mm else 1e12)
    return [dict(pos[lab], pitch_mm=s_t * zs / (zs - pos[lab]["z_mm"]), pitch_err_mm=err) for lab in labels]


class PositionsTest(unittest.TestCase):
    def test_the_distances_match_the_cad_tables(self):
        pos = {p["label"]: p for p in col.positions(6)}
        self.assertAlmostEqual(pos["5B"]["z_mm"], 10.4, places=2)       # flange_trough.py's table: the nearest groove to the camera flange
        self.assertAlmostEqual(pos["0A"]["z_mm"], 137.6, places=1)      # and the one nearest the laser flange
        self.assertEqual(len(pos), 12)

    def test_the_gap_between_the_windows(self):
        self.assertAlmostEqual(col.spacing_gap_mm(3), 50.0, places=6)   # the instrument's sample path
        self.assertAlmostEqual(col.spacing_gap_mm(6), 120.6, places=1)

    def test_the_lens_is_just_behind_the_nearest_groove_to_the_laser(self):
        p = {p["label"]: p for p in col.positions(6)}["0A"]
        self.assertAlmostEqual(p["lens_mm"], 3.2, places=1)
        self.assertAlmostEqual(p["z_mm"] + p["lens_mm"], 6 * col.PITCH + 2.55 - 2.95, places=1)      # the lens's distance from the sensor

    def test_default_labels_are_the_nearest_and_the_furthest(self):
        self.assertEqual(col.default_labels(6), ("5B", "0A"))
        self.assertEqual(col.default_labels(3), ("2B", "0A"))

    def test_other_spacings_are_refused(self):
        with self.assertRaises(ValueError):
            col.positions(2)
        with self.assertRaises(ValueError):
            col.position(6, "6A")


class AnalyseTest(unittest.TestCase):
    def run_case(self, offset, labels=("5B", "0A")):
        return col.analyse(measured(6, labels, offset))

    def test_a_collimated_beam(self):
        a = self.run_case(0.0)
        self.assertAlmostEqual(a["ratio"], 1.0, places=6)
        self.assertEqual(a["verdict"], "collimated")
        self.assertEqual(a["direction"], "anticlockwise")           # a ratio of exactly one needs no move; the sign is of no consequence
        self.assertAlmostEqual(a["move_mm"], 0.0, places=6)

    def test_a_spreading_beam_needs_the_fibre_moved_away_by_the_offset(self):
        for offset in (0.05, 0.2, 0.4, 1.0):
            a = self.run_case(offset)
            self.assertGreater(a["ratio"], 1.0)
            self.assertTrue(a["spreading"])
            self.assertEqual(a["direction"], "anticlockwise")
            self.assertAlmostEqual(a["move_mm"], offset, delta=0.003 * offset + 1e-4)
            self.assertAlmostEqual(a["turns"], offset / 0.5, delta=0.01 * offset / 0.5 + 1e-3)

    def test_a_converging_beam_needs_the_fibre_moved_towards_the_lens(self):
        a = self.run_case(-0.6)
        self.assertLess(a["ratio"], 1.0)
        self.assertFalse(a["spreading"])
        self.assertEqual(a["direction"], "clockwise")
        self.assertAlmostEqual(a["move_mm"], -0.6, delta=0.003)
        self.assertEqual(a["verdict"], "adjust")

    def test_the_verdict_steps_with_the_offset(self):
        self.assertEqual(self.run_case(0.05)["verdict"], "collimated")
        self.assertEqual(self.run_case(0.2)["verdict"], "close")
        self.assertEqual(self.run_case(0.5)["verdict"], "adjust")

    def test_the_apparent_source_is_the_lens_distance_divided_into_the_focal_length_squared(self):
        a = self.run_case(0.2)
        self.assertAlmostEqual(a["source_mm"], col.F_EFF_MM ** 2 / 0.2, delta=0.01 * col.F_EFF_MM ** 2 / 0.2)

    def test_a_middle_position_in_the_line_changes_nothing(self):
        a2 = self.run_case(0.4)
        a3 = self.run_case(0.4, ("5B", "3A", "0A"))
        self.assertEqual(a3["points"], 3)
        self.assertAlmostEqual(a3["move_mm"], a2["move_mm"], delta=1e-4)

    def test_the_error_follows_the_pitch_errors(self):
        quiet = col.analyse(measured(6, ("5B", "0A"), 0.2, err=1e-5))
        noisy = col.analyse(measured(6, ("5B", "0A"), 0.2, err=1e-3))
        self.assertGreater(noisy["move_err_mm"], 50 * quiet["move_err_mm"])
        self.assertGreater(noisy["ratio_err"], 50 * quiet["ratio_err"])

    def test_a_result_inside_its_error_counts_as_collimated(self):
        a = col.analyse(measured(6, ("5B", "0A"), 0.15, err=8e-3))
        self.assertGreater(a["move_err_mm"], 0.075)
        self.assertEqual(a["verdict"], "collimated")

    def test_one_position_is_not_enough(self):
        with self.assertRaises(ValueError):
            col.analyse(measured(6, ("5B",), 0.2))
        with self.assertRaises(ValueError):
            col.analyse(measured(6, ("5B", "5B"), 0.2))

    def test_advice_names_the_direction_and_the_turns(self):
        text = col.advice(self.run_case(0.4))
        self.assertIn("0.80 turns anticlockwise", text)
        self.assertIn("away from the lens", text)
        text = col.advice(self.run_case(-0.4))
        self.assertIn("clockwise", text)
        self.assertIn("towards the lens", text)
        self.assertEqual(col.advice(self.run_case(0.0)), "No adjustment is needed.")


if __name__ == "__main__":
    unittest.main()
