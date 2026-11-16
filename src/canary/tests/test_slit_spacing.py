# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for tools/slit_spacing.py with synthetic frames of three slits whose spacing grows with distance as in a divergent beam. Skipped when
numpy is missing. Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import os
import sys
import tempfile
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

try:
    import numpy as np
    import slit_spacing as ss
except ImportError:      # numpy not installed
    np = None


def write_frame(path, pitch_px, centre_px=640.0, width_px=170.0, dark=52.0, lit=95.0, blur_px=12.0, noise=0.8, seed=0):
    """Frame file with three bright slits (an edge blur of blur_px) spaced pitch_px apart, the middle one at centre_px."""
    x = np.arange(ss.WIDTH, dtype=float)
    prof = np.full(ss.WIDTH, dark)
    for k in (-1, 0, 1):
        c = centre_px + k * pitch_px
        up = 0.5 * (1 + np.tanh((x - (c - width_px / 2)) / blur_px))
        down = 0.5 * (1 + np.tanh((x - (c + width_px / 2)) / blur_px))
        prof += (lit - dark) * (up - down)
    img = prof[None, :] + np.random.default_rng(seed).normal(0, noise, (ss.HEIGHT, ss.WIDTH))
    px = np.clip(np.round(img), 0, 225).astype(np.uint8)
    with open(path, "wb") as f:
        f.write(b"\x00" * 8 + px.tobytes() + b"seq=1;pixel_um=3.0;sha256=00")


def run(root, name, pitch_px, frames=3, **kw):
    folder = os.path.join(root, name)
    os.makedirs(folder)
    for i in range(frames):
        write_frame(os.path.join(folder, "frame_%06d.tiff" % i), pitch_px, seed=i, **kw)
    return folder


@unittest.skipIf(np is None, "numpy not installed")
class SlitSpacingTest(unittest.TestCase):
    def pitch_mm(self, folder):
        res, n = ss.run_pitches(folder, (100, 620))
        self.assertEqual(len(res), n)
        return float(np.mean([r[0] for r in res])) * 3.0 / 1000.0

    def test_the_pitch_is_found_from_the_edges(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertAlmostEqual(self.pitch_mm(run(d, "a", 500.0)), 500.0 * 3.0 / 1000.0, delta=0.002)

    def test_a_beam_with_the_same_pitch_at_every_distance_gives_no_curvature(self):
        with tempfile.TemporaryDirectory() as d:
            zs = [25.0, 105.0]
            pitches = [self.pitch_mm(run(d, "z%d" % z, 500.0)) for z in zs]
            s0, inv_r, *_ = ss.fit(zs, pitches)
            self.assertAlmostEqual(inv_r * 1000.0, 0.0, delta=0.01)            # per m

    def test_a_diverging_beam_gives_its_radius_of_curvature(self):
        R = 3000.0                                                              # mm
        with tempfile.TemporaryDirectory() as d:
            zs = [25.0, 55.0, 105.0]
            pitches = [self.pitch_mm(run(d, "z%d" % z, 480.0 * (1 + z / R))) for z in zs]
            s0, inv_r, *_ = ss.fit(zs, pitches)
            self.assertAlmostEqual(1.0 / inv_r, R, delta=0.15 * R)
            self.assertGreater(inv_r, 0)

    def test_a_converging_beam_gives_a_negative_value(self):
        with tempfile.TemporaryDirectory() as d:
            zs = [25.0, 105.0]
            pitches = [self.pitch_mm(run(d, "z%d" % z, 500.0 * (1 - z / 4000.0))) for z in zs]
            self.assertLess(ss.fit(zs, pitches)[1], 0)

    def test_a_slit_cut_off_by_the_frame_edge_is_skipped_and_the_pitch_still_found(self):
        with tempfile.TemporaryDirectory() as d:
            f = run(d, "a", 500.0, centre_px=470.0)                             # the left slit is half outside the frame
            self.assertAlmostEqual(self.pitch_mm(f), 1.5, delta=0.004)

    def test_slits_of_unequal_width_do_not_change_the_pitch(self):
        x = np.arange(ss.WIDTH, dtype=float)
        prof = np.full(ss.WIDTH, 52.0)
        for c, w in ((140.0, 180.0), (640.0, 150.0), (1140.0, 165.0)):           # printed slits differ by 10 %
            prof += 43.0 * (0.5 * (1 + np.tanh((x - (c - w / 2)) / 12.0)) - 0.5 * (1 + np.tanh((x - (c + w / 2)) / 12.0)))
        self.assertAlmostEqual(ss.centre_pitch(prof)[0], 500.0, delta=2.0)

    def test_a_diffraction_pattern_with_lobes_gives_the_centre_of_the_slit(self):
        x = np.arange(ss.WIDTH, dtype=float)
        prof = np.full(ss.WIDTH, 52.0)
        for c in (200.0, 680.0):                                               # two lobes, with a dip between them, each side of the centre
            for off in (-35.0, 35.0):
                prof += 30.0 * np.exp(-0.5 * ((x - (c + off)) / 20.0) ** 2) + 12.0 * np.exp(-0.5 * ((x - c) / 70.0) ** 2) * 0.5
        self.assertAlmostEqual(ss.centre_pitch(prof)[0], 480.0, delta=3.0)

    def test_no_slits_gives_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            f = run(d, "flat", 500.0, lit=52.0)
            self.assertEqual(ss.run_pitches(f, (100, 620))[0], [])


if __name__ == "__main__":
    unittest.main()
