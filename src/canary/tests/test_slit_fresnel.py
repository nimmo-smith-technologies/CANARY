# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for tools/slit_fresnel.py with synthetic profiles made from its own diffraction model (coarse pixels, so a fit takes a second or two),
and a frame file for the reading code. Skipped when numpy or scipy is missing. Run from src/canary/tests:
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
    import slit_fresnel as sf
except ImportError:      # numpy or scipy not installed
    np = None

PIXEL = 0.012            # mm: four of the sensor's pixels per sample, to keep the fits quick
LAM = 0.660e-3


def profile(centres, widths, z, n=320, a0=80.0, a1=4.0, b=52.0, sigma=0.02, noise=0.6, seed=0):
    """A profile of three slits at the given centres (mm) and widths, at distance z, made with the model itself plus noise."""
    x = np.arange(n) * PIXEL
    p = np.array([centres[1], centres[1] - centres[0], centres[2] - centres[1]] + list(widths) + [a0, a1, b, sigma])
    return sf.model(p, x, z, LAM) + np.random.default_rng(seed).normal(0, noise, n)


def profile2(centres, widths, z, n=320, a0=80.0, a1=4.0, b=52.0, sigma=0.02, noise=0.6, seed=0):
    """As profile(), for the flange trough's two-slit target: the model's reference slit is the first."""
    x = np.arange(n) * PIXEL
    p = np.array([centres[0], centres[1] - centres[0]] + list(widths) + [a0, a1, b, sigma])
    return sf.model(p, x, z, LAM, 2) + np.random.default_rng(seed).normal(0, noise, n)


@unittest.skipIf(np is None, "numpy or scipy not installed")
class SlitFresnelTest(unittest.TestCase):
    def fit(self, prof, z):
        q, err, rms = sf.fit_profile(prof, z, PIXEL, LAM)
        return sf.centres_of(q), q, err, rms

    def test_the_centres_are_recovered_close_to_the_sensor(self):
        c, q, err, rms = self.fit(profile((0.5, 2.0, 3.5), (0.62, 0.56, 0.6), 6.9), 6.9)
        np.testing.assert_allclose(c, (0.5, 2.0, 3.5), atol=0.003)
        self.assertLess(rms, 2.5)               # the noise is 0.6: close to the sensor the fit settles a little above it, with the centres right

    def test_the_centres_are_recovered_far_from_the_sensor_where_each_slit_is_a_pattern_of_lobes(self):
        for centres in ((0.45, 1.95, 3.45), (0.9, 2.4, 3.9)):
            c, q, err, rms = self.fit(profile(centres, (0.65, 0.53, 0.62), 91.9), 91.9)
            np.testing.assert_allclose(c, centres, atol=0.006, err_msg=str(centres))
            self.assertLess(rms, 1.5)

    def test_unequal_pitches_are_found_and_the_error_is_small(self):
        c, q, err, rms = self.fit(profile((0.5, 2.04, 3.56), (0.6, 0.6, 0.6), 91.9), 91.9)
        self.assertAlmostEqual(q[1], 1.54, delta=0.006)
        self.assertAlmostEqual(q[2], 1.52, delta=0.006)
        self.assertTrue(0 < err[1] < 0.01)

    def test_a_pitch_that_is_one_per_cent_smaller_is_seen_as_one_per_cent(self):
        a = self.fit(profile((0.5, 2.03, 3.56), (0.6, 0.6, 0.6), 91.9, seed=1), 91.9)[1]
        b = self.fit(profile((0.5, 2.03 - 0.0153, 3.56 - 0.0153 - 0.0153), (0.6, 0.6, 0.6), 91.9, seed=2), 91.9)[1]
        self.assertAlmostEqual(b[1] / a[1], 0.99, delta=0.002)
        self.assertAlmostEqual(b[2] / a[2], 0.99, delta=0.002)

    def test_radius_of_curvature_from_the_ratio(self):
        self.assertAlmostEqual(sf.radius(0.925, 6.9, 91.9) / 1000.0, -1.14, delta=0.02)      # converging
        self.assertGreater(sf.radius(1.01, 6.9, 91.9), 0)                                   # diverging
        self.assertIsNone(sf.radius(1.0, 6.9, 91.9))                                         # no change: infinite
        # s(z) = s0 (1 + z / R) gives the ratio back
        R = -3000.0
        r = (1 + 91.9 / R) / (1 + 6.9 / R)
        self.assertAlmostEqual(sf.radius(r, 6.9, 91.9), R, delta=1.0)

    def test_two_slits_the_centres_and_the_pitch_are_recovered_near_and_far(self):
        for z, centres in ((10.4, (0.95, 2.95)), (91.9, (0.93, 2.95)), (137.6, (0.9, 2.95))):
            prof = profile2(centres, (0.62, 0.58), z)
            q, err, rms = sf.fit_profile(prof, z, PIXEL, LAM, pitch_guess=2.0, n=2)
            np.testing.assert_allclose(sf.centres_of(q, 2), centres, atol=0.008, err_msg="z=%s" % z)
            self.assertAlmostEqual(q[1], centres[1] - centres[0], delta=0.008)
            self.assertTrue(0 < err[1] < 0.02)

    def test_two_slits_a_one_per_cent_change_of_pitch_is_seen_as_one_per_cent(self):
        a = sf.fit_profile(profile2((0.7, 2.7), (0.6, 0.6), 91.9, seed=1), 91.9, PIXEL, LAM, pitch_guess=2.0, n=2)[0]
        b = sf.fit_profile(profile2((0.7, 2.68), (0.6, 0.6), 91.9, seed=2), 91.9, PIXEL, LAM, pitch_guess=2.0, n=2)[0]
        self.assertAlmostEqual(b[1] / a[1], 0.99, delta=0.004)

    def test_the_centres_and_their_packing_agree_for_two_and_three_slits(self):
        for n, c in ((2, (0.7, 2.7)), (3, (0.5, 2.03, 3.56))):
            arr = np.array(c)
            p = sf.pack_centres(arr, n)
            self.assertEqual(len(p), n)
            np.testing.assert_allclose(sf.centres_of(np.array(p + [0.6] * n + [1, 0, 0, 0]), n), arr)

    def test_the_command_line_takes_two_slits(self):
        with tempfile.TemporaryDirectory() as d:
            for name, centres, z in (("near", (1.0, 3.0), 10.4), ("far", (0.9, 2.95), 137.6)):
                os.makedirs(os.path.join(d, name))
                x = np.arange(sf.WIDTH) * 0.003
                p = np.array([centres[0], centres[1] - centres[0], 0.6, 0.6, 80.0, 0.0, 50.0, 0.02])
                row = np.clip(sf.model(p, x, z, 660e-6, 2), 0, 255).astype(np.uint8)
                px = np.tile(row, (sf.HEIGHT, 1))
                with open(os.path.join(d, name, "frame_000000.tiff"), "wb") as f:
                    f.write(b"\x00" * 8 + px.tobytes() + b"seq=1;sha256=00")
            self.assertEqual(sf.main(["10.4:" + os.path.join(d, "near"), "137.6:" + os.path.join(d, "far"), "--slits", "2"]), 0)

    def test_the_folder_of_frames_is_averaged_and_the_rows_collapsed(self):
        with tempfile.TemporaryDirectory() as d:
            for i, level in enumerate((50, 70)):
                px = np.full((sf.HEIGHT, sf.WIDTH), level, np.uint8)
                px[:, 100:200] += 30
                with open(os.path.join(d, "frame_%06d.tiff" % i), "wb") as f:
                    f.write(b"\x00" * 8 + px.tobytes() + b"seq=1;sha256=00")
            prof, n = sf.mean_profile(d, (100, 620))
            self.assertEqual((n, len(prof)), (2, sf.WIDTH))
            self.assertAlmostEqual(prof[0], 60.0)
            self.assertAlmostEqual(prof[150], 90.0)


if __name__ == "__main__":
    unittest.main()
