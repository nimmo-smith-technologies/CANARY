"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from web import branding  # noqa: E402

LOGO = ('<svg width="480" height="112" xmlns="http://www.w3.org/2000/svg">\n'
        '  <svg x="30" y="24" width="64" height="64" viewBox="0 0 64 64"><circle cx="32" cy="32" r="3"/></svg>\n'
        '  <text x="112" y="58">CANARY</text>\n</svg>\n')


class BrandingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self.override, self.default = d / "etc", d / "branding"
        self.override.mkdir()
        self.default.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def b(self):
        return branding.Branding(self.override, [self.default])

    def test_with_no_files_the_page_gets_plain_text_and_no_notice(self):
        b = self.b()
        self.assertEqual(b.describe(), {"title": "CANARY", "notice": "", "logo": None, "favicon": False, "touch_icon": False})
        self.assertIsNone(b.logo())
        self.assertIsNone(b.touch_icon())
        self.assertIsNone(b.favicon())

    def test_the_default_logo_notice_and_derived_icon(self):
        (self.default / "canary-logo.svg").write_text(LOGO)
        (self.default / "notice.txt").write_text("# comment\n\nCANARY is a trademark of X.\n# another\n")
        d = self.b().describe()
        self.assertEqual(d, {"title": "CANARY", "notice": "CANARY is a trademark of X.", "logo": "default",
                             "favicon": True, "touch_icon": False})
        icon = self.b().favicon().decode()
        self.assertIn('<rect width="64" height="64" rx="12" fill="#ffffff"/>', icon)
        self.assertIn('<circle cx="32" cy="32" r="3"/>', icon)
        self.assertNotIn("CANARY</text>", icon)  # the mark only, not the wordmark
        ET.fromstring(icon)

    def test_a_custom_logo_replaces_the_default_and_no_canary_icon_is_derived(self):
        (self.default / "canary-logo.svg").write_text(LOGO)
        (self.override / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        b = self.b()
        self.assertEqual(b.logo(), b"<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.assertIsNone(b.favicon())
        self.assertEqual(b.describe()["logo"], "custom")

    def test_the_home_screen_icon_is_the_default_png_unless_the_build_has_its_own_logo_or_icon(self):
        (self.default / "canary-logo.svg").write_text(LOGO)
        (self.default / "apple-touch-icon.png").write_bytes(b"\x89PNG default")
        self.assertEqual(self.b().touch_icon(), b"\x89PNG default")
        self.assertTrue(self.b().describe()["touch_icon"])
        (self.override / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.assertIsNone(self.b().touch_icon())          # no CANARY icon for a build with its own logo
        (self.override / "apple-touch-icon.png").write_bytes(b"\x89PNG own")
        self.assertEqual(self.b().touch_icon(), b"\x89PNG own")

    def test_the_real_home_screen_icon_is_a_180_pixel_png_when_docs_are_present(self):
        original = Path(__file__).resolve().parents[3] / "docs" / "branding" / "apple-touch-icon.png"
        if not original.exists():
            self.skipTest("docs/branding is not present")
        data = original.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual((int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")), (180, 180))

    def test_a_custom_icon_is_used(self):
        (self.default / "canary-logo.svg").write_text(LOGO)
        (self.override / "favicon.svg").write_text("<svg/>")
        self.assertEqual(self.b().favicon(), b"<svg/>")

    def test_brand_conf_sets_the_title_and_notice(self):
        (self.default / "notice.txt").write_text("CANARY is a trademark of X.\n")
        (self.override / "brand.conf").write_text("# mine\nTITLE=YourBrand Sampler\nNOTICE=YourBrand is a trademark of its owner.\n")
        b = self.b()
        self.assertEqual((b.title(), b.notice()), ("YourBrand Sampler", "YourBrand is a trademark of its owner."))

    def test_an_empty_notice_setting_removes_the_default_notice(self):
        (self.default / "notice.txt").write_text("CANARY is a trademark of X.\n")
        (self.override / "brand.conf").write_text("NOTICE=\n")
        self.assertEqual(self.b().notice(), "")

    def test_artwork_without_the_expected_mark_gives_no_icon(self):
        (self.default / "canary-logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.assertIsNone(self.b().favicon())

    def test_the_search_order_prefers_the_first_default_directory(self):
        other = Path(self._tmp.name) / "docs-branding"
        other.mkdir()
        (self.default / "canary-logo.svg").write_text(LOGO)
        (other / "canary-logo.svg").write_text("<svg/>")
        self.assertEqual(branding.Branding(self.override, [self.default, other]).logo(), LOGO.encode())
        self.assertEqual(branding.Branding(self.override, [Path("/nonexistent"), other]).logo(), b"<svg/>")

    def test_the_real_canary_artwork_yields_an_icon_when_docs_are_present(self):
        original = Path(__file__).resolve().parents[3] / "docs" / "branding" / "canary-logo.svg"
        if not original.exists():
            self.skipTest("docs/branding is not present")
        icon = branding.favicon_from_logo(original.read_text())
        self.assertIsNotNone(icon)
        ET.fromstring(icon)


if __name__ == "__main__":
    unittest.main()
