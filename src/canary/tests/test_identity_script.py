"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Tests of system/canary-identity: the real script, run against temporary
directories with the hostname and avahi commands replaced by recorders.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "system" / "canary-identity"
MAC = "98:03:8E:9F:22:E5"
ID = "canary-98038e9f22e5"
HOSTS = "127.0.0.1\tlocalhost\n127.0.1.1\tcanary-dev.localdomain canary-dev\n\n::1\tlocalhost\n"


class IdentityScriptTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.id_file = self.dir / "etc" / "system-id"
        self.hosts = self.dir / "hosts"
        self.hosts.write_text(HOSTS)
        self.net = self.dir / "net"
        self.log = self.dir / "calls.log"
        rec = self.dir / "record"
        rec.write_text('#!/bin/sh\necho "$(basename "$0") $*" >> "%s"\n' % self.log)
        rec.chmod(0o755)
        for name in ("set-hostname", "avahi"):
            (self.dir / name).symlink_to(rec)
        self.env = dict(
            os.environ,
            CANARY_ID_FILE=str(self.id_file), CANARY_NET_DIR=str(self.net),
            CANARY_HOSTS_FILE=str(self.hosts), CANARY_CURRENT_HOSTNAME="canary-dev",
            CANARY_SET_HOSTNAME_CMD=str(self.dir / "set-hostname"),
            CANARY_AVAHI_CMD=str(self.dir / "avahi"))

    def tearDown(self):
        self._tmp.cleanup()

    def dongle(self, mac=MAC):
        d = self.net / "wlan0"
        d.mkdir(parents=True, exist_ok=True)
        (d / "address").write_text(mac + "\n")

    def run_script(self, *args, **env):
        return subprocess.run([str(SCRIPT), *args], env=dict(self.env, **env),
                              capture_output=True, text=True)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_creates_the_id_from_the_mac_and_sets_the_hostname(self):
        self.dongle()
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.id_file.read_text(), ID + "\n")
        self.assertEqual(oct(self.id_file.stat().st_mode & 0o777), "0o644")
        self.assertIn("set-hostname canary-22e5", self.calls())
        self.assertIn("avahi", " ".join(self.calls()))

    def test_the_hosts_entry_follows_the_hostname_and_other_lines_survive(self):
        self.dongle()
        self.run_script()
        text = self.hosts.read_text()
        self.assertIn("127.0.1.1\tcanary-22e5\n", text)
        self.assertNotIn("canary-dev", text)
        self.assertIn("127.0.0.1\tlocalhost", text)
        self.assertIn("::1\tlocalhost", text)

    def test_a_hosts_entry_is_added_when_there_is_none(self):
        self.hosts.write_text("127.0.0.1\tlocalhost\n")
        self.dongle()
        self.run_script()
        self.assertEqual(self.hosts.read_text(), "127.0.0.1\tlocalhost\n127.0.1.1\tcanary-22e5\n")

    def test_an_existing_id_is_kept_when_the_dongle_is_replaced(self):
        self.dongle("11:22:33:44:55:66")
        self.id_file.parent.mkdir(parents=True)
        self.id_file.write_text(ID + "\n")
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.id_file.read_text(), ID + "\n")
        self.assertIn("set-hostname canary-22e5", self.calls())  # follows the ID, not the new dongle

    def test_nothing_is_done_when_the_hostname_is_already_right(self):
        self.dongle()
        self.id_file.parent.mkdir(parents=True)
        self.id_file.write_text(ID + "\n")
        r = self.run_script(CANARY_CURRENT_HOSTNAME="canary-22e5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.hosts.read_text(), HOSTS)

    def test_without_the_dongle_no_id_is_created(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0)
        self.assertFalse(self.id_file.exists())
        self.assertEqual(self.calls(), [])

    def test_an_unusable_mac_creates_no_id(self):
        for mac in ("00:00:00:00:00:00", "garbage", ""):
            self.dongle(mac)
            r = self.run_script()
            self.assertNotEqual(r.returncode, 0, mac)
            self.assertFalse(self.id_file.exists(), mac)
        self.assertEqual(self.calls(), [])

    def test_an_empty_id_file_is_replaced(self):
        self.dongle()
        self.id_file.parent.mkdir(parents=True)
        self.id_file.write_text("")
        self.run_script()
        self.assertEqual(self.id_file.read_text(), ID + "\n")

    def test_an_id_of_another_form_is_kept_and_the_hostname_left_alone(self):
        self.dongle()
        self.id_file.parent.mkdir(parents=True)
        self.id_file.write_text("bench-unit-7\n")
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.id_file.read_text(), "bench-unit-7\n")
        self.assertEqual(self.calls(), [])
        self.assertIn("hostname left alone", r.stderr)

    def brand(self, text):
        conf = self.dir / "brand.conf"
        conf.write_text(text)
        self.env["CANARY_BRAND_CONF"] = str(conf)

    def test_a_builds_own_brand_sets_the_id_and_hostname_prefix(self):
        self.dongle()
        self.brand("# mine\nBRAND=YourBrand\n")
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.id_file.read_text(), "yourbrand-98038e9f22e5\n")
        self.assertIn("set-hostname yourbrand-22e5", self.calls())

    def test_an_invalid_brand_falls_back_to_canary_with_a_warning(self):
        for bad in ("9lives", "has space", "way-too-long-a-name-for-this", "under_score"):
            self.id_file.unlink(missing_ok=True)
            self.log.unlink(missing_ok=True)
            self.dongle()
            self.brand("BRAND=%s\n" % bad)
            r = self.run_script()
            self.assertEqual(r.returncode, 0, bad)
            self.assertEqual(self.id_file.read_text(), ID + "\n", bad)
            self.assertIn("invalid BRAND", r.stderr)

    def test_an_existing_id_with_another_prefix_keeps_it_and_leaves_the_hostname(self):
        self.dongle()
        self.id_file.parent.mkdir(parents=True)
        self.id_file.write_text(ID + "\n")  # created as canary-...
        self.brand("BRAND=yourbrand\n")
        r = self.run_script()
        self.assertEqual(self.id_file.read_text(), ID + "\n")
        self.assertEqual(self.calls(), [])
        self.assertIn("hostname left alone", r.stderr)

    def test_dry_run_changes_nothing(self):
        self.dongle()
        r = self.run_script("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.id_file.exists())
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.hosts.read_text(), HOSTS)
        self.assertIn("would create", r.stdout)


if __name__ == "__main__":
    unittest.main()
