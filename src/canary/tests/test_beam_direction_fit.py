# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for tools/beam_direction_fit.py with synthetic frames: a Gaussian beam of known direction, deviation and size, saturated and
clipped by the frame edge, written as frame files. Skipped when numpy is missing. Run from src/canary/tests:
    python3 -m unittest discover -s . -p "test_*.py"
"""
import math
import os
import sys
import tempfile
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(here), "tools"))

try:
    import numpy as np
    import beam_direction_fit as bdf
except ImportError:      # numpy not installed
    np = None


def write_frame(path, cx_px, cy_px, w_px, peak=900.0, background=6.0, noise=1.0, seed=0):
    """Frame file: 8 header bytes, pixels, then the metadata text. A Gaussian beam (1/e^2 radius w_px) centred at (cx, cy), clipping at 225 as the camera does."""
    yy, xx = np.mgrid[0:bdf.HEIGHT, 0:bdf.WIDTH]
    img = background + peak * np.exp(-2 * ((xx - cx_px) ** 2 + (yy - cy_px) ** 2) / w_px ** 2)
    img = img + np.random.default_rng(seed).normal(0, noise, img.shape)
    px = np.clip(np.round(img), 0, 225).astype(np.uint8)
    with open(path, "wb") as f:
        f.write(b"\x00" * 8 + px.tobytes() + b"seq=1;pixel_um=3.0;sha256=00")


def make_runs(root, deviation_deg, clock_deg, distances, tip=(0.1, -0.05), na=0.11, pixel_um=3.0, frames=2, peak=300.0):
    """Beam of deviation and clock direction (image axes = jig axes: u right, v up) with its axis at `tip` (u, v) mm at the fibre tip."""
    s = math.tan(math.radians(deviation_deg))
    su, sv = s * math.sin(math.radians(clock_deg)), s * math.cos(math.radians(clock_deg))
    folders = []
    for d in distances:
        folder = os.path.join(root, "d%g" % d)
        os.makedirs(folder)
        u, v = tip[0] + su * d, tip[1] + sv * d
        cx = bdf.CENTRE[0] + u * 1000 / pixel_um
        cy = bdf.CENTRE[1] - v * 1000 / pixel_um
        w_px = na * d * 1000 / pixel_um
        for i in range(frames):
            write_frame(os.path.join(folder, "frame_%06d.tiff" % i), cx, cy, w_px, peak=peak, seed=i)
        folders.append("%g:%s" % (d, folder))
    return folders


@unittest.skipIf(np is None, "numpy not installed")
class BeamDirectionTest(unittest.TestCase):
    def check(self, deviation, clock, distances=(5, 8, 11), **kw):
        with tempfile.TemporaryDirectory() as tmp:
            runs = make_runs(tmp, deviation, clock, distances, **kw)
            points = {}
            for spec in runs:
                d, folder = spec.split(":", 1)
                pts, n = bdf.run_centres(folder)
                self.assertEqual(len(pts), n)
                points[float(d)] = pts
            return bdf.analyse(points)

    def test_recovers_angle_and_clock_direction(self):
        for dev, clock in ((3.7, 0), (3.7, 90), (3.7, 215), (2.0, 300)):
            r = self.check(dev, clock)
            self.assertAlmostEqual(r["angle_deg"], dev, delta=0.15, msg=(dev, clock))
            diff = (r["clock_deg"] - clock + 180) % 360 - 180
            self.assertLess(abs(diff), 3.0, msg=(dev, clock, r))
            self.assertLess(r["rms_mm"], 0.02)

    def test_recovers_the_beam_position_at_the_tip(self):
        r = self.check(3.7, 120, tip=(0.20, -0.10))
        self.assertAlmostEqual(r["u0"], 0.20, delta=0.03)
        self.assertAlmostEqual(r["v0"], -0.10, delta=0.03)

    def test_flip_and_rotation(self):
        r = self.check(3.7, 60)
        points = {}
        with tempfile.TemporaryDirectory() as tmp:
            for spec in make_runs(tmp, 3.7, 60, (5, 8, 11)):
                d, folder = spec.split(":", 1)
                points[float(d)] = bdf.run_centres(folder)[0]
        flipped = bdf.analyse(points, flip_x=True)
        self.assertLess(abs((flipped["clock_deg"] - (360 - r["clock_deg"]) + 180) % 360 - 180), 1e-6)
        rotated = bdf.analyse(points, rotate_deg=-90)       # a counterclockwise turn of -90 degrees is clockwise by 90
        self.assertLess(abs((rotated["clock_deg"] - (r["clock_deg"] + 90) + 180) % 360 - 180), 1e-6)

    def test_frames_stored_rotated_are_turned_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "frame_000000.tiff")
            write_frame(path, 800, 300, 40, peak=300.0)
            plain = bdf.run_centres(tmp)[0][0]
            with open(path, "rb") as f:
                raw = f.read()
            px = raw[8:8 + bdf.WIDTH * bdf.HEIGHT][::-1]          # rotated by 180 degrees
            with open(path, "wb") as f:
                f.write(raw[:8] + px + raw[8 + bdf.WIDTH * bdf.HEIGHT:] + b";orientation=rot180")
            turned = bdf.run_centres(tmp)[0][0]
            self.assertAlmostEqual(plain[0], turned[0], delta=0.01)
            self.assertAlmostEqual(plain[1], turned[1], delta=0.01)

    def test_beam_wider_than_the_frame_still_found(self):
        # at 15 mm the beam is about 3.3 mm wide (1/e^2 radius), the sensor 2.2 mm tall; the peak is lowered so that the wings are not all saturated
        r = self.check(3.7, 0, distances=(5, 10, 15), peak=300.0)
        self.assertAlmostEqual(r["angle_deg"], 3.7, delta=0.3)

    def test_fully_saturated_frame_gives_no_centre(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_frame(os.path.join(tmp, "frame_000000.tiff"), 640, 400, 3000, peak=900.0)
            self.assertEqual(bdf.run_centres(tmp), ([], 1))

    def test_no_beam(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "frame_000000.tiff")
            write_frame(path, 640, 400, 30, peak=0.0)
            pts, n = bdf.run_centres(tmp)
            self.assertEqual((len(pts), n), (0, 1))


if __name__ == "__main__":
    unittest.main()
