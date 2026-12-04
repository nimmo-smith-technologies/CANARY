# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""The root helper that applies a WiFi name/passphrase change (src/wifi/canary-wifi-apply), run as a subprocess with its
paths and the restart overridden by environment variables."""
import json
import os
import pwd
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[2] / "wifi" / "canary-wifi-apply"
CONF = "SSID=OldNet\nPASSPHRASE=oldpassphrase\nCHANNEL=6\n# a comment\n"


class WifiApplyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self.conf, self.request = d / "wifi.conf", d / "request.json"
        self.conf.write_text(CONF)
        self.conf.chmod(0o600)

    def tearDown(self):
        self._tmp.cleanup()

    def run_helper(self, request=None, raw=None, owner_any=True):
        if request is not None:
            self.request.write_text(json.dumps(request))
        if raw is not None:
            self.request.write_bytes(raw)
        env = dict(os.environ, CANARY_WIFI_CONF=str(self.conf), CANARY_WIFI_REQUEST=str(self.request),
                   CANARY_WIFI_NO_RESTART="1")
        if owner_any:
            env["CANARY_WIFI_ANY_OWNER"] = "1"
        else:
            env.pop("CANARY_WIFI_ANY_OWNER", None)
        return subprocess.run([sys.executable, str(HELPER)], env=env, capture_output=True, text=True, timeout=20)

    def test_a_new_name_and_passphrase_replace_the_old_ones_and_keep_the_rest(self):
        r = self.run_helper({"ssid": "NewNet", "passphrase": "a new passphrase"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.conf.read_text(), "SSID=NewNet\nPASSPHRASE=a new passphrase\nCHANNEL=6\n# a comment\n")
        self.assertEqual(stat.S_IMODE(self.conf.stat().st_mode), 0o600)
        self.assertFalse(self.request.exists())
        self.assertNotIn("a new passphrase", r.stdout + r.stderr)

    def test_only_what_is_asked_is_changed(self):
        self.assertEqual(self.run_helper({"ssid": "OnlyName"}).returncode, 0)
        self.assertEqual(self.conf.read_text(), CONF.replace("OldNet", "OnlyName"))
        self.assertEqual(self.run_helper({"passphrase": "different phrase"}).returncode, 0)
        self.assertIn("PASSPHRASE=different phrase\n", self.conf.read_text())
        self.assertIn("SSID=OnlyName\n", self.conf.read_text())

    def test_missing_settings_are_added(self):
        self.conf.write_text("CHANNEL=6\n")
        self.assertEqual(self.run_helper({"ssid": "X", "passphrase": "12345678"}).returncode, 0)
        self.assertEqual(self.conf.read_text(), "CHANNEL=6\nSSID=X\nPASSPHRASE=12345678\n")

    def test_bad_values_are_refused_and_the_config_is_untouched(self):
        bad = [{"ssid": ""}, {"ssid": "x" * 33}, {"ssid": "tab\tname"}, {"ssid": "café"}, {"ssid": 5},
               {"passphrase": "short"}, {"passphrase": "p" * 64}, {"passphrase": "line\nbreak1"}, {"passphrase": "cafécafé"},
               {"other": "x"}, {}, ["ssid"], {"ssid": "ok", "extra": 1}]
        for req in bad:
            r = self.run_helper(req)
            self.assertEqual(r.returncode, 1, req)
            self.assertEqual(self.conf.read_text(), CONF, req)
            self.assertFalse(self.request.exists(), req)            # a refused request is removed

    def test_a_request_that_is_not_json_or_too_large_is_refused(self):
        for raw in (b"not json", b"{" + b" " * 2000 + b"}"):
            self.assertEqual(self.run_helper(raw=raw).returncode, 1)
            self.assertEqual(self.conf.read_text(), CONF)
            self.assertFalse(self.request.exists())

    def test_a_link_is_refused_and_not_followed(self):
        target = Path(self._tmp.name) / "elsewhere.json"
        target.write_text(json.dumps({"ssid": "Hijack"}))
        self.request.symlink_to(target)
        self.assertEqual(self.run_helper().returncode, 1)
        self.assertEqual(self.conf.read_text(), CONF)
        self.assertTrue(target.exists())                            # only the link is removed

    @unittest.skipIf(os.geteuid() == 0 or os.geteuid() in [u.pw_uid for u in pwd.getpwall() if u.pw_name == "canary"],
                     "a request owned by root, or by the canary user, is acceptable only when the tests are run as another user")
    def test_a_request_not_owned_by_the_canary_user_is_refused(self):
        r = self.run_helper({"ssid": "NewNet"}, owner_any=False)       # owned by whoever runs the tests, who is not canary
        self.assertEqual(r.returncode, 1)                               # (also refused where there is no canary user at all)
        self.assertEqual(self.conf.read_text(), CONF)

    def test_no_request_is_not_an_error(self):
        r = self.run_helper()
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.conf.read_text(), CONF)


if __name__ == "__main__":
    unittest.main()
