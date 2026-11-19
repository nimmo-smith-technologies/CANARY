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

    # ---- transmit power limit (TXPOWER_DBM) ----

    def limit_line(self, out):
        return [l for l in out.splitlines() if l.startswith("# transmit power limit:")][0]

    def test_the_default_power_limit_is_10_dbm_and_is_saved_on_first_start(self):
        r = self.dry_run()
        self.assertEqual(self.limit_line(r.stdout), "# transmit power limit: 10 dBm")
        self.assertIn("TXPOWER_DBM=10", self.conf.read_text())

    def test_a_configured_power_limit_is_used(self):
        self.dry_run()
        self.conf.write_text(self.conf.read_text().replace("TXPOWER_DBM=10", "TXPOWER_DBM=4"))
        self.assertEqual(self.limit_line(self.dry_run().stdout), "# transmit power limit: 4 dBm")

    def test_a_power_limit_with_a_leading_zero_is_read_as_decimal(self):
        self.conf.write_text("SSID=TEST\nPASSPHRASE=abcdefgh\nTXPOWER_DBM=08\n")
        self.assertEqual(self.limit_line(self.dry_run().stdout), "# transmit power limit: 8 dBm")
        self.assertEqual(self.start("exit 0")[1], ["phy phy3 set sar_specs 0 0:32"])

    def test_a_missing_power_limit_in_an_older_conf_file_uses_the_default_silently(self):
        self.conf.write_text("SSID=TEST\nPASSPHRASE=abcdefgh\nCHANNEL=6\nCOUNTRY=GB\n")
        r = self.dry_run()
        self.assertEqual(self.limit_line(r.stdout), "# transmit power limit: 10 dBm")
        self.assertNotIn("TXPOWER_DBM", r.stderr)

    def test_an_invalid_power_limit_falls_back_with_a_warning(self):
        for bad in ("21", "abc", "-3", "7.5"):
            self.conf.write_text("SSID=TEST\nPASSPHRASE=abcdefgh\nTXPOWER_DBM=%s\n" % bad)
            r = self.dry_run()
            self.assertEqual(self.limit_line(r.stdout), "# transmit power limit: 10 dBm", bad)
            self.assertIn("invalid TXPOWER_DBM", r.stderr)

    def start(self, iw_script, phy="phy3", hostapd="/bin/true"):
        """Run the script for real with a fake iw and a hostapd that does nothing; returns (result, iw calls, without the
        'iw phy X info' queries of the access-point check)."""
        calls = self.dir / "iw_calls"
        iw = self.dir / "iw"
        iw.write_text("#!/bin/sh\necho \"$@\" >> %s\n%s\n" % (calls, iw_script))
        iw.chmod(0o755)
        if phy:
            (self.dir / "net" / "wlan0" / "phy80211").mkdir(exist_ok=True)
            (self.dir / "net" / "wlan0" / "phy80211" / "name").write_text(phy + "\n")
        env = dict(self.env, CANARY_IW=str(iw), CANARY_HOSTAPD=str(hostapd), CANARY_AP_RETRY_DELAY="0")
        r = subprocess.run([str(SCRIPT), "wlan0"], env=env, capture_output=True, text=True)
        raw = calls.read_text().splitlines() if calls.exists() else []
        return r, [x for x in raw if not x.endswith(" info")]

    def test_the_sar_limit_is_applied_in_quarter_dbm_before_hostapd_starts(self):
        r, calls = self.start("exit 0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls, ["phy phy3 set sar_specs 0 0:40"])
        self.assertIn("limited to 10 dBm (phy3, SAR limit)", r.stderr)

    def test_a_configured_limit_is_scaled_to_quarter_dbm(self):
        self.dry_run()
        self.conf.write_text(self.conf.read_text().replace("TXPOWER_DBM=10", "TXPOWER_DBM=0"))
        self.assertEqual(self.start("exit 0")[1], ["phy phy3 set sar_specs 0 0:0"])

    def test_without_sar_support_iw_txpower_is_the_fallback(self):
        r, calls = self.start('case "$*" in *sar_specs*) exit 1;; esac; exit 0')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls[-1], "dev wlan0 set txpower fixed 1000")
        self.assertEqual(len([c for c in calls if "sar_specs" in c]), 3)
        self.assertIn("iw set txpower; no SAR support", r.stderr)
        self.assertIn("requested as 10 dBm", r.stderr)
        self.assertIn("may ignore it", r.stderr)
        self.assertNotIn("transmit power set to", r.stderr)

    def test_if_nothing_works_the_ap_still_starts_with_a_warning(self):
        r, calls = self.start("exit 1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("could not limit the transmit power", r.stderr)

    def test_a_missing_wiphy_does_not_stop_the_ap(self):
        r, calls = self.start("exit 0", phy=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls, [])
        self.assertIn("no wiphy found", r.stderr)


    INFO_WITH_AP = r"""case "$*" in *" info") printf 'Wiphy phy3\n\tSupported interface modes:\n\t\t * IBSS\n\t\t * managed\n\t\t * AP\n\t\t * AP/VLAN\n\tBand 1:\n'; exit 0;; esac; exit 0"""
    INFO_WITHOUT_AP = r"""case "$*" in *" info") printf 'Wiphy phy3\n\tSupported interface modes:\n\t\t * managed\n\t\t * monitor\n\t\t * AP/VLAN\n\tBand 1:\n'; exit 0;; esac; exit 0"""

    def marker_hostapd(self):
        marker = self.dir / "hostapd_ran"
        script = self.dir / "hostapd"
        script.write_text("#!/bin/sh\ntouch %s\n" % marker)
        script.chmod(0o755)
        return script, marker

    def test_a_driver_that_lists_ap_mode_starts_normally(self):
        script, marker = self.marker_hostapd()
        r, calls = self.start(self.INFO_WITH_AP, hostapd=script)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(marker.exists())
        self.assertEqual(calls, ["phy phy3 set sar_specs 0 0:40"])

    def test_a_driver_without_ap_mode_stops_with_status_78_and_one_clear_message(self):
        script, marker = self.marker_hostapd()
        r, calls = self.start(self.INFO_WITHOUT_AP, hostapd=script)
        self.assertEqual(r.returncode, 78, r.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(calls, [])                                  # the power limit is not tried either
        self.assertIn("cannot run an access point", r.stderr)
        self.assertIn("managed,monitor,AP/VLAN", r.stderr)
        self.assertEqual(r.stderr.count("cannot run an access point"), 1)

    def test_unreadable_interface_modes_leave_the_decision_to_hostapd(self):
        script, marker = self.marker_hostapd()
        r, calls = self.start("exit 1", hostapd=script)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(marker.exists())
        r2, _ = self.start("exit 0", hostapd=script)                # iw prints no modes at all
        self.assertEqual(r2.returncode, 0, r2.stderr)

    def test_the_service_does_not_restart_after_status_78(self):
        unit = (SCRIPT.parent / "canary-ap.service").read_text()
        self.assertIn("RestartPreventExitStatus=78", unit)
        self.assertIn("Restart=on-failure", unit)


if __name__ == "__main__":
    unittest.main()
