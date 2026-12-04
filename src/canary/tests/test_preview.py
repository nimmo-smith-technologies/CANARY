"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The reconstruction preview (issue #40). The tests that reconstruct need numpy and scipy, which the board's
image does not have; they are skipped where those are missing.
"""
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acquisition  # noqa: E402
from hardware import HEIGHT, WIDTH  # noqa: E402
from web import capture, png, preview, reconstruct, server  # noqa: E402
from web.app import WebApp  # noqa: E402
from web.branding import Branding  # noqa: E402

HAVE_NUMPY = preview.available()
needs_numpy = unittest.skipUnless(HAVE_NUMPY, "numpy and scipy are not installed")


def decode_png(data):
    """(width, height, pixels, text) of an 8-bit grayscale PNG; checks every CRC."""
    assert data[:8] == png.SIGNATURE
    pos, chunks = 8, {}
    while pos < len(data):
        n, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        assert struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0] == zlib.crc32(tag + body) & 0xFFFFFFFF
        chunks.setdefault(tag, []).append(body)
        pos += 12 + n
    w, h = struct.unpack(">II", chunks[b"IHDR"][0][:8])
    raw = zlib.decompress(b"".join(chunks[b"IDAT"]))
    rows = [raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h)]
    return w, h, b"".join(rows), b"".join(chunks.get(b"tEXt", [])).decode("latin-1")


def synthetic_frame():
    """A reproducible hologram-like 8-bit frame (rings and noise)."""
    import numpy as np
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
    r2 = (xx - 400.0) ** 2 + (yy - 300.0) ** 2
    rng = np.random.default_rng(5)
    im = 120 + 60 * np.cos(r2 / 900.0) * np.exp(-r2 / 90000.0) + rng.normal(0, 6, (HEIGHT, WIDTH))
    return np.clip(im, 1, 254).astype(np.uint8)


def reference_plane(frame, pixel_um, wavelength_nm, n, offset_mm, z_mm):
    """PyOPIA's reconstruction written out directly: complex kernel exp(-j f^2 z / 2k) on the shifted spectrum, the real part squared."""
    import numpy as np
    import scipy.fft as fft
    h, w = frame.shape
    im = frame.astype(np.float64)
    im /= im.mean()
    spectrum = fft.fft2(im)
    spectrum[:, 0] = 0
    spectrum[0, :] = 0
    spectrum = fft.fftshift(spectrum)
    x = (np.arange(w) - w / 2) / (w / 2)
    y = ((np.arange(h) - h / 2) / (h / 2)).reshape(h, 1)
    f = (np.pi / (pixel_um / 1e6)) * (x[None, :] ** 2 + y ** 2) ** 0.5
    k = 2 * np.pi / (wavelength_nm * 1e-9)
    zz = z_mm * 1e-3 / n + offset_mm * 1e-3
    return (fft.ifft2(spectrum * np.exp(-1j * f ** 2 * zz / (2 * k))).real) ** 2


def write_frame(path, frame, desc="test"):
    acquisition.write_tiff_gray8(path, frame.tobytes(), desc)


@needs_numpy
class ReconstructionTests(unittest.TestCase):
    def test_a_plane_matches_the_direct_reconstruction_at_any_depth(self):
        import numpy as np
        frame = synthetic_frame()
        plan = reconstruct.Plan(frame, 3.0, 565.0, 1.33, 5.0)
        for z in (0.0, 12.3, 27.77, 49.999):
            ref = reference_plane(frame, 3.0, 565.0, 1.33, 5.0, z)
            got = plan.plane(z)
            self.assertEqual(got.dtype, np.float32)
            self.assertLess(np.abs(got - ref).max() / ref.max(), 5e-6, z)

    def test_the_zero_order_notch_is_a_raised_cosine_that_keeps_a_fraction_at_zero_frequency(self):
        import numpy as np
        g = reconstruct.notch(np, 64, 64, 8, 0.25)
        self.assertAlmostEqual(float(g[0]), 0.25, places=6)
        self.assertAlmostEqual(float(g[4]), 0.25 + 0.75 * 0.5, places=6)       # half way up the slope
        self.assertTrue(np.all(g[8:57] == 1.0))
        self.assertAlmostEqual(float(g[60]), float(g[4]), places=6)           # the negative frequencies mirror the positive
        self.assertTrue(np.all(np.diff(g[:9]) > 0))

    def test_the_notch_width_and_keep_are_settings_that_default_to_the_first_row_and_column_only(self):
        p = reconstruct.parse({}, 64, 64)
        self.assertEqual((p["zero_width"], p["zero_keep"]), (0, 0.0))
        p = reconstruct.parse({"zero_width": "10", "zero_keep": "0.5"}, 64, 64)
        self.assertEqual((p["zero_width"], p["zero_keep"]), (10, 0.5))
        with self.assertRaises(ValueError):
            reconstruct.parse({"zero_width": "500"}, 64, 64)
        with self.assertRaises(ValueError):
            reconstruct.parse({"zero_keep": "2"}, 64, 64)

    def test_a_plane_with_a_notch_matches_the_spectrum_multiplied_by_the_same_gains(self):
        import numpy as np
        frame = synthetic_frame()
        h, w = frame.shape
        plan = reconstruct.Plan(frame, 3.0, 565.0, 1.33, 5.0, zero_width=5, zero_keep=0.3)
        base = reconstruct.Plan(frame, 3.0, 565.0, 1.33, 5.0, zero_width=0)
        full = np.fft.fft2(frame.astype(np.float64) / frame.astype(np.float64).mean())
        gain = reconstruct.notch(np, h, h, 5, 0.3)[:, None].astype(np.float64) * reconstruct.notch(np, w, w, 5, 0.3)[None, :]
        full = full * gain
        full[0, 0] = 0
        self.assertLess(np.abs(plan.spectrum - full[:, : w // 2 + 1]).max() / np.abs(full).max(), 1e-5)
        self.assertEqual(abs(plan.spectrum[0, 0]), 0.0)
        self.assertEqual(abs(base.spectrum[0, 3]), 0.0)                      # the default still zeroes the whole first row and column
        self.assertGreater(abs(plan.spectrum[0, 3]), 0.0)                      # the notch keeps a fraction of them

    def test_a_binned_hologram_gives_the_half_size_plane_with_double_pixels(self):
        import numpy as np
        frame = synthetic_frame()
        binned = frame.astype(np.float64).reshape(HEIGHT // 2, 2, WIDTH // 2, 2).mean(axis=(1, 3))
        plan = reconstruct.Plan(binned, 6.0, 565.0, 1.33, 5.0)
        ref = reference_plane(binned, 6.0, 565.0, 1.33, 5.0, 20.0)
        got = plan.plane(20.0)
        self.assertEqual(got.shape, (HEIGHT // 2, WIDTH // 2))
        self.assertLess(np.abs(got - ref).max() / ref.max(), 5e-6)

    def test_a_black_frame_or_odd_sides_are_refused(self):
        import numpy as np
        with self.assertRaises(ValueError):
            reconstruct.Plan(np.zeros((8, 8), np.uint8), 3.0, 565.0, 1.33, 0.0)
        with self.assertRaises(ValueError):
            reconstruct.Plan(np.ones((7, 8), np.uint8), 3.0, 565.0, 1.33, 0.0)

    def test_the_curve_is_monotonic_and_can_be_inverted(self):
        import numpy as np
        up, down = reconstruct.curve(0.5, False), reconstruct.curve(0.5, True)
        self.assertEqual((int(up[0]), int(up[-1])), (0, 255))
        self.assertTrue((np.diff(up.astype(int)) >= 0).all())
        self.assertTrue(((up.astype(int) + down.astype(int)) == 255).all())
        self.assertGreater(int(reconstruct.curve(0.5, False)[100]), int(reconstruct.curve(1.0, False)[100]))  # lower gamma lifts the dim end

    def test_tiff_frames_are_read_and_anything_else_is_refused(self):
        import numpy as np
        frame = synthetic_frame()
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "frame_20261009T200612_123ms_000001.tiff"
            write_frame(good, frame)
            self.assertTrue(np.array_equal(reconstruct.read_tiff_gray8(good, WIDTH, HEIGHT), frame))
            bad = Path(d) / "x.tiff"
            bad.write_bytes(b"not a tiff at all")
            with self.assertRaises(ValueError):
                reconstruct.read_tiff_gray8(bad, WIDTH, HEIGHT)
            short = Path(d) / "short.tiff"
            short.write_bytes(good.read_bytes()[:5000])
            with self.assertRaises(Exception):
                reconstruct.read_tiff_gray8(short, WIDTH, HEIGHT)

    def test_the_png_rows_helper_matches_the_status_page_encoder(self):
        pixels = bytes((x * 3 + y * 5) % 256 for y in range(7) for x in range(11))
        raw = b"".join(b"\x00" + pixels[y * 11:(y + 1) * 11] for y in range(7))
        self.assertEqual(png.encode_raw(11, 7, raw, "d", 3), png.encode_gray8(11, 7, pixels, "d", 3))


class FakeApp:
    def __init__(self, data_root):
        self.data_root = data_root
        self.busy = None
        self.cap = None

    def acquiring(self):
        return self.busy

    def latest(self):
        return self.cap


def make_run(root, name, frames, descs=None):
    run = Path(root) / name
    run.mkdir(parents=True)
    names = []
    for i, frame in enumerate(frames):
        fname = "frame_20261009T200{:03d}_{:03d}ms_{:06d}.tiff".format(i, 100 + i, i)
        write_frame(run / fname, frame, descs[i] if descs else "test")
        names.append(fname)
    return names


HAVE_NUMPY_ONLY = False
try:
    import numpy  # noqa: F401
    HAVE_NUMPY_ONLY = True
except ImportError:
    pass


@unittest.skipUnless(HAVE_NUMPY_ONLY, "numpy is not installed")
class BackgroundFromFramesTests(unittest.TestCase):
    def test_frames_are_spread_evenly_over_the_run(self):
        self.assertEqual(reconstruct.spread_indices(5, 10), [0, 1, 2, 3, 4])
        self.assertEqual(reconstruct.spread_indices(100, 10), [0, 11, 22, 33, 44, 55, 66, 77, 88, 99])
        self.assertEqual(reconstruct.spread_indices(3, 2), [0, 2])

    def test_the_nearest_frames_are_as_many_before_as_after_and_never_the_frame_itself(self):
        self.assertEqual(reconstruct.nearest_indices(100, 50, 10), [45, 46, 47, 48, 49, 51, 52, 53, 54, 55])
        self.assertEqual(reconstruct.nearest_indices(100, 2, 10), [0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11][:10])   # near the start: all of the room before, the rest after
        self.assertEqual(reconstruct.nearest_indices(100, 99, 4), [95, 96, 97, 98])
        self.assertEqual(reconstruct.nearest_indices(4, 1, 10), [0, 2, 3])                                     # fewer frames than asked for: all the others

    def test_the_middle_value_ignores_a_particle_that_is_in_one_frame_and_the_mean_does_not(self):
        import numpy as np
        frames = [np.full((HEIGHT, WIDTH), 100, np.uint8) for _ in range(5)]
        frames[2][10:20, 10:20] = 20                                   # a dark particle in one frame
        med, d = reconstruct.background_from_frames(np, frames, "median")
        mean, _ = reconstruct.background_from_frames(np, frames, "mean")
        self.assertEqual(med.dtype, np.float32)
        self.assertEqual(float(med[15, 15]), 100.0)
        self.assertAlmostEqual(float(mean[15, 15]), 84.0, places=3)
        self.assertEqual((d["frames"], d["stat"]), (5, "median"))
        self.assertAlmostEqual(d["level"], 100.0, places=2)
        self.assertEqual((d["level_min"] < d["level_max"], d["saturated_pct"]), (True, 0.0))

    def test_two_frames_are_needed(self):
        import numpy as np
        with self.assertRaises(ValueError):
            reconstruct.background_from_frames(np, [np.zeros((HEIGHT, WIDTH), np.uint8)], "mean")

    def test_the_request_settings_for_a_background_are_checked(self):
        p = reconstruct.parse({"bgmode": "local", "bgn": "12", "bgstat": "mean"}, WIDTH, HEIGHT)
        self.assertEqual((p["bgmode"], p["bgn"], p["bgstat"]), ("local", 12, "mean"))
        p = reconstruct.parse({}, WIDTH, HEIGHT)
        self.assertEqual((p["bgmode"], p["bgn"], p["bgstat"]), ("none", 10, "median"))
        for bad in ({"bgn": "1"}, {"bgn": "31"}, {"bgstat": "mode"}, {"bgmode": "run1"}):
            with self.assertRaises(ValueError):
                reconstruct.parse(bad, WIDTH, HEIGHT)


@needs_numpy
class ServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.frame = synthetic_frame()
        self.names = make_run(self.root, "run1", [self.frame, self.frame[::-1].copy(), self.frame.T[:HEIGHT, :WIDTH].copy()])
        self.app = FakeApp(self.root)
        self.pv = preview.PreviewService(self.app, idle_s=3600)
        self.seq = 0

    def tearDown(self):
        if self.pv._timer is not None:
            self.pv._timer.cancel()
        self._tmp.cleanup()

    def ask(self, **kw):
        self.seq += 1
        q = {"src": "run", "run": "run1", "index": "0", "z": "10", "x": "0", "y": "0", "w": str(WIDTH), "h": str(HEIGHT),
             "ds": "2", "seq": str(self.seq), "cid": "t"}
        q.update({k: str(v) for k, v in kw.items()})
        return self.pv.render(q)

    def test_frames_of_a_run_are_listed_in_time_order(self):
        info = self.pv.frame_info("run1")
        self.assertEqual(info["count"], 3)
        self.assertEqual(self.pv.frame_info("run1", 2)["name"], self.names[2])
        with self.assertRaises(ValueError):
            self.pv.frame_info("run1", 3)
        with self.assertRaises(FileNotFoundError):
            self.pv.frame_info("nope")
        with self.assertRaises(FileNotFoundError):
            self.pv.frame_info("../etc")

    def test_the_image_has_the_size_the_region_and_resolution_ask_for(self):
        for kw, size in (({"ds": 2}, (WIDTH // 2, HEIGHT // 2)), ({"ds": 1}, (WIDTH, HEIGHT)), ({"ds": 4}, (WIDTH // 4, HEIGHT // 4)),
                         ({"ds": 2, "proc": 2}, (WIDTH // 2, HEIGHT // 2)), ({"ds": 4, "proc": 2}, (WIDTH // 4, HEIGHT // 4)),
                         ({"ds": 1, "x": 300, "y": 200, "w": 640, "h": 400}, (640, 400))):
            data, d = self.ask(**kw)
            w, h, pixels, text = decode_png(data)
            self.assertEqual((w, h), size, kw)
            self.assertEqual(len(pixels), w * h)
        self.assertIn("not for quantitative use", text)

    def test_a_region_past_the_edge_is_trimmed(self):
        data, _ = self.ask(ds=1, x=1000, y=HEIGHT - 100, w=640, h=400)
        w, h, _, _ = decode_png(data)
        self.assertEqual((w, h), (WIDTH - 1000, 100))

    def test_contrast_limits_gamma_and_shading(self):
        import numpy as np
        _, auto = self.ask(clip=1)
        _, auto0 = self.ask(clip=0)
        self.assertLess(auto0["lo"], auto["lo"])
        self.assertGreater(auto0["hi"], auto["hi"])
        _, fixed = self.ask(mode="static", lo=0.001, hi=0.5)
        self.assertEqual((fixed["lo"], fixed["hi"]), (0.001, 0.5))
        a, _ = self.ask(inv=0, gamma=0.7)
        b, _ = self.ask(inv=1, gamma=0.7)
        pa, pb = decode_png(a)[2], decode_png(b)[2]
        self.assertTrue((np.frombuffer(pa, np.uint8).astype(int) + np.frombuffer(pb, np.uint8).astype(int) == 255).all())

    def test_a_repeat_at_the_same_depth_is_served_from_the_cache(self):
        self.assertEqual(self.ask(z=7)[1]["cache"], "miss")
        self.assertEqual(self.ask(z=7, ds=1, x=100, y=100, w=400, h=300)[1]["cache"], "hit")
        self.assertEqual(self.ask(z=7, offset_mm=3)[1]["cache"], "miss")  # other settings make another plane

    def test_the_depth_moves_the_focus(self):
        a, _ = self.ask(z=5)
        b, _ = self.ask(z=30)
        self.assertNotEqual(decode_png(a)[2], decode_png(b)[2])

    def test_another_frame_and_the_latest_capture_are_sources(self):
        a, da = self.ask(index=0)
        b, db = self.ask(index=1)
        self.assertNotEqual(decode_png(a)[2], decode_png(b)[2])
        self.assertTrue(db["source"].startswith("frame_20261009T200001_101ms_000001"))
        with self.assertRaises(FileNotFoundError):
            self.ask(src="capture")
        self.app.cap = capture.Capture(b"", {"captured_unix": 5.0, "captured_utc": "2026-10-15T09:30:00Z"}, self.frame.tobytes())
        _, dc = self.ask(src="capture")
        self.assertEqual(dc["source"], "capture_20261015T093000Z")
        self.assertEqual(self.pv.info()["capture"]["captured_unix"], 5.0)

    def test_an_older_request_from_the_same_page_is_dropped_but_not_another_pages(self):
        base = {"src": "run", "run": "run1", "index": "0", "z": "10", "w": str(WIDTH), "h": str(HEIGHT), "ds": "4"}
        self.pv.render(dict(base, seq="5", cid="a"))
        with self.assertRaises(preview.Superseded):
            self.pv.render(dict(base, seq="3", cid="a"))
        self.pv.render(dict(base, seq="1", cid="b"))

    def test_nothing_is_computed_while_the_camera_is_in_use(self):
        self.app.busy = "acquisition"
        with self.assertRaises(preview.PreviewBusy):
            self.ask()
        self.assertEqual(self.pv.info()["busy"], "acquisition")

    def test_settings_out_of_range_are_refused(self):
        for kw in ({"z": "nan"}, {"z": "abc"}, {"pixel_um": 0}, {"offset_mm": -1}, {"wavelength_nm": 5000}, {"n": 0.5},
                   {"gamma": 0}, {"clip": 50}, {"ds": 0}, {"ds": 1000}, {"x": -5}):
            with self.assertRaises(ValueError, msg=str(kw)):
                self.ask(**kw)

    def test_release_drops_what_is_kept(self):
        self.ask()
        self.assertTrue(self.pv._renderer.planes and self.pv._renderer.plans and self.pv._frames)
        self.pv.release()
        self.assertFalse(self.pv._renderer.planes or self.pv._renderer.plans or self.pv._frames or self.pv._names)


class SharedModuleTests(unittest.TestCase):
    def test_the_reconstruction_module_imports_nothing_from_the_instrument(self):
        # reconstruct.py is copied unchanged to the CANARY-explorer repository (SYNC.md there): standard library only at import
        import ast
        tree = ast.parse(Path(reconstruct.__file__).read_text())
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add((node.module or "").split(".")[0] or "." * node.level)
        self.assertEqual(modules - {"collections", "math", "struct", "sys", "time", "numpy", "scipy"}, set())


class UnavailableTests(unittest.TestCase):
    def test_without_numpy_the_preview_says_why_and_nothing_else_breaks(self):
        saved = reconstruct._NP
        reconstruct._NP = None
        try:
            with mock.patch.dict(sys.modules, {"numpy": None}), mock.patch.object(reconstruct, "EXTRA_LIB", Path("/nonexistent")):
                pv = preview.PreviewService(FakeApp("/nonexistent"))
                info = pv.info()
                self.assertFalse(info["available"])
                self.assertIn("numpy", info["reason"])
                self.assertEqual(info["defaults"]["pixel_um"], 3.0)
                with self.assertRaises(preview.PreviewUnavailable):
                    pv.render({"src": "capture"})
        finally:
            reconstruct._NP = saved


class Fakes:
    class Collector:
        def collect(self):
            return {"system_id": "canary-22e5", "time_unix": 1.0}

    class Grabber:
        def grab(self):
            return capture.Capture(png.encode_gray8(2, 2, bytes(4)), {"captured_unix": 1.0}, None)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.app = WebApp(Fakes.Collector(), Fakes.Grabber(), Branding(self.root / "etc", [self.root / "branding"]),
                          lock_path=str(self.root / "camera.lock"), data_root=str(self.root / "data"),
                          state_path=str(self.root / "state.json"), preview_defaults={"offset_mm": 12.0},
                          power_check=lambda: False)
        (self.root / "data").mkdir()
        self.httpd = server.make_server(self.app, "127.0.0.1", 0, quiet=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=lambda: self.httpd.serve_forever(poll_interval=0.02), daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.app.preview._timer is not None:
            self.app.preview._timer.cancel()
        self._tmp.cleanup()

    def get(self, path):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path), timeout=20) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_the_preview_page_and_its_files_are_served_and_linked_from_the_status_page(self):
        for path, ctype in (("/preview", "text/html"), ("/preview.js", "text/javascript"), ("/preview-live.js", "text/javascript"), ("/preview.css", "text/css")):
            code, headers, body = self.get(path)
            self.assertEqual(code, 200, path)
            self.assertTrue(headers["Content-Type"].startswith(ctype), path)
            self.assertGreater(len(body), 500, path)
        self.assertIn(b'href="/preview"', self.get("/")[2])
        self.assertIn(b'href="/"', self.get("/preview")[2])

    def test_info_reports_the_defaults_the_server_was_given(self):
        code, _, body = self.get("/api/preview/info")
        info = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(info["defaults"]["offset_mm"], 12.0)
        self.assertEqual(info["defaults"]["pixel_um"], 3.0)
        self.assertEqual(info["frame"], {"width": WIDTH, "height": HEIGHT})
        self.assertIsNone(info["capture"])
        self.assertEqual(info["available"], HAVE_NUMPY)

    @needs_numpy
    def test_a_stored_frames_external_pressure_and_temperature_are_sent_when_it_has_them(self):
        make_run(self.root / "data", "run1", [synthetic_frame(), synthetic_frame(), synthetic_frame()],
                 ["seq=0;pressure_dbar=10.099;temperature_c=20.679", "seq=1;pressure_dbar=NA;temperature_c=11.700", "seq=2"])
        base = "src=run&run=run1&z=10&x=0&y=0&w=%d&h=%d&ds=8&cid=a&index=" % (WIDTH, HEIGHT)
        _, h0, _ = self.get("/api/preview/plane.png?" + base + "0&seq=1")
        self.assertEqual((h0["X-Pressure-Dbar"], h0["X-Temperature-C"]), ("10.099", "20.679"))
        _, h1, _ = self.get("/api/preview/plane.png?" + base + "1&seq=2")
        self.assertEqual(h1["X-Temperature-C"], "11.7")
        self.assertNotIn("X-Pressure-Dbar", h1)                                               # NA: no header
        _, h2, _ = self.get("/api/preview/plane.png?" + base + "2&seq=3")
        self.assertNotIn("X-Pressure-Dbar", h2)
        self.assertNotIn("X-Temperature-C", h2)

    @needs_numpy
    def test_a_background_made_from_the_frames_of_the_run_corrects_the_frame_and_says_what_it_used(self):
        import numpy as np
        rng = np.random.default_rng(3)
        def noisy(level):
            return np.clip(level + rng.normal(0, 4, (HEIGHT, WIDTH)), 1, 254).astype(np.uint8)
        frames = [synthetic_frame()] + [noisy(120) for _ in range(5)]
        descs = ["seq=%d;exposure_us=100;laser_duty_pct=60;gain=0" % i for i in range(6)]
        descs[1] = "seq=1;exposure_us=5000;laser_duty_pct=60;gain=0"
        make_run(self.root / "data", "run1", frames, descs)
        make_run(self.root / "data", "single", [synthetic_frame()])
        base = "src=run&run=run1&index=0&z=10&x=0&y=0&w=%d&h=%d&ds=8&cid=a&seq=" % (WIDTH, HEIGHT)
        _, h0, plain = self.get("/api/preview/plane.png?" + base + "1")
        self.assertNotIn("X-Background", h0)                                                    # nothing asked for: as before
        _, h1, fixed = self.get("/api/preview/plane.png?" + base + "2&bgmode=fixed")
        self.assertIn("fixed, 6 frames spread over the run, median", h1["X-Background"])
        self.assertIn("exposure_us differs between the background's frames (100, 5000)", h1["X-Background-Warn"])    # frame 1 was recorded at another exposure
        self.assertNotEqual(plain, fixed)                                                       # the background changed the picture
        _, h2, _ = self.get("/api/preview/plane.png?" + base.replace("index=0", "index=3") + "3&bgmode=local&bgn=4&bgstat=mean")
        self.assertIn("local, 4 nearest frames, mean", h2["X-Background"])
        self.assertIn("exposure_us differs between the background's frames (100, 5000)", h2["X-Background-Warn"])    # frames 1, 2, 4 and 5 are used, and frame 1 is at another exposure
        _, h3, single = self.get("/api/preview/plane.png?" + base.replace("run=run1", "run=single") + "4&bgmode=fixed")
        self.assertIn("no background", h3["X-Background"])
        self.assertEqual(single, self.get("/api/preview/plane.png?" + base.replace("run=run1", "run=single") + "5")[2])   # one frame cannot make a background: shown as it is
        _, hr0, raw0 = self.get("/api/preview/plane.png?" + base.replace("index=0", "index=3") + "9&view=raw")
        self.assertNotIn("X-Background", hr0)
        _, h4, raw1 = self.get("/api/preview/plane.png?" + base.replace("index=0", "index=3") + "10&bgmode=local&view=raw")
        self.assertIn("local, 5 nearest frames", h4["X-Background"])                          # the raw view is corrected too
        self.assertNotEqual(raw0, raw1)
        a, b = decode_png(raw0)[2], decode_png(raw1)[2]
        self.assertLess(abs(sum(a) / len(a) - sum(b) / len(b)), 3.0)                            # in the same grey range: the mean level is kept
        self.assertEqual(self.get("/api/preview/plane.png?" + base + "11&bgmode=fixed&bgn=99")[0], 400)
        self.assertEqual(self.get("/api/preview/plane.png?" + base + "12&bgmode=run1")[0], 400)

    @needs_numpy
    def test_a_plane_is_served_with_its_headers_and_errors_are_json(self):
        make_run(self.root / "data", "run1", [synthetic_frame()])
        self.assertEqual(json.loads(self.get("/api/preview/frame?run=run1&index=0")[2])["count"], 1)
        q = "src=run&run=run1&index=0&z=10&x=0&y=0&w=%d&h=%d&ds=4&seq=1&cid=a" % (WIDTH, HEIGHT)
        code, headers, body = self.get("/api/preview/plane.png?" + q)
        self.assertEqual(code, 200)
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(decode_png(body)[:2], (WIDTH // 4, HEIGHT // 4))
        self.assertTrue(headers["X-Source"].startswith("frame_"))
        self.assertIn("recon;dur=", headers["Server-Timing"])
        self.assertLess(float(headers["X-Lo"]), float(headers["X-Hi"]))
        self.assertEqual(self.get("/api/preview/plane.png?" + q.replace("seq=1", "seq=0"))[0], 409)   # an older request
        self.assertEqual(self.get("/api/preview/plane.png?" + q.replace("z=10", "z=oops") + "5")[0], 400)
        self.assertEqual(self.get("/api/preview/plane.png?src=run&run=none&index=0&seq=9&cid=a")[0], 404)
        self.assertEqual(self.get("/api/preview/plane.png?src=capture&seq=9&cid=a")[0], 404)     # nothing captured yet
        with mock.patch.object(self.app, "acquiring", return_value="acquisition"):
            code, _, body = self.get("/api/preview/plane.png?" + q.replace("seq=1", "seq=20"))
        self.assertEqual(code, 409)
        self.assertIn("camera is in use", json.loads(body)["error"])
        self.assertEqual(self.get("/api/preview/nothing")[0], 404)

    def test_without_numpy_the_answer_is_503_and_the_status_page_still_works(self):
        saved = reconstruct._NP
        reconstruct._NP = None
        try:
            with mock.patch.dict(sys.modules, {"numpy": None}), mock.patch.object(reconstruct, "EXTRA_LIB", Path("/nonexistent")):
                self.assertEqual(self.get("/api/preview/plane.png?src=capture&seq=1&cid=a")[0], 503)
                self.assertFalse(json.loads(self.get("/api/preview/info")[2])["available"])
                self.assertEqual(self.get("/api/status")[0], 200)
        finally:
            reconstruct._NP = saved


if __name__ == "__main__":
    unittest.main()
