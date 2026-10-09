"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Tests of wifi/canary-ap: the real script, in --dry-run, against temporary paths.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "wifi" / "canary-ap"


class ApScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        (self.dir / "net" / "wlan0").mkdir(parents=True)
        (self.dir / "net" / "wlan0" / "address").write_text("98:03:8e:9f:22:e5\n")
        self.conf = self.dir / "wifi.conf"
        self.brand = self.dir / "brand.conf"
        self.env = dict(os.environ, CANARY_WIFI_CONF=str(self.conf), CANARY_AP_RUN=str(self.dir / "run"),
                        CANARY_NET_DIR=str(self.dir / "net"), CANARY_BRAND_CONF=str(self.brand))

    def tearDown(self):
        self._tmp.cleanup()

    def dry_run(self):
        return subprocess.run([str(SCRIPT), "--dry-run", "wlan0"], env=self.env, capture_output=True, text=True)

    def ssid(self, out):
        return [l for l in out.splitlines() if l.startswith("ssid=")][0][5:]

    def test_the_default_ssid_is_canary_plus_the_mac_suffix(self):
        r = self.dry_run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ssid(r.stdout), "CANARY-22E5")
        self.assertIn("SSID=CANARY-22E5", self.conf.read_text())

    def test_a_builds_own_brand_gives_its_own_prefix_in_capitals(self):
        self.brand.write_text("BRAND=yourbrand\n")
        self.assertEqual(self.ssid(self.dry_run().stdout), "YOURBRAND-22E5")

    def test_an_invalid_brand_falls_back_with_a_warning(self):
        self.brand.write_text("BRAND=9bad name\n")
        r = self.dry_run()
        self.assertEqual(self.ssid(r.stdout), "CANARY-22E5")
        self.assertIn("invalid BRAND", r.stderr)

    def test_a_saved_ssid_is_kept_when_the_brand_changes_later(self):
        self.dry_run()
        self.brand.write_text("BRAND=yourbrand\n")
        self.assertEqual(self.ssid(self.dry_run().stdout), "CANARY-22E5")

    def test_the_passphrase_is_hidden_in_the_dry_run_output(self):
        out = self.dry_run().stdout
        self.assertIn("wpa_passphrase=(hidden)", out)
        self.assertNotIn("ocean-intelligence", out)


if __name__ == "__main__":
    unittest.main()
