"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("tidy_boot", Path(__file__).resolve().parents[2] / "system" / "tidy-boot.py")
tb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tb)

APPEND = "    append console=ttyS2,115200n8 root=/dev/mmcblk1p3 ro rootfstype=ext4 rootwait net.ifnames=0"
STOCK = """menu title PocketBeagle 2 microSD (extlinux.conf) (swap enabled)

timeout 50

default canary-wifi

label microSD (failsafe)
    kernel /Image.gz
%(a)s
    fdtdir /

label copy microSD to eMMC
    kernel /Image.gz
%(a)s init=/usr/sbin/init-beagle-flasher
    fdtdir /
    initrd /initrd.img

label canary
    kernel /Image.gz
%(a)s
    fdtdir /
    fdtoverlays /overlays/a.dtbo
    #initrd /initrd.img

label canary-wifi
    kernel /Image.gz
%(a)s
    fdtdir /
    fdtoverlays /overlays/a.dtbo /overlays/b.dtbo
    #initrd /initrd.img

label techlab
    kernel /Image.gz
%(a)s
    fdtdir /
""" % {"a": APPEND}


class TidyBootTests(unittest.TestCase):
    def test_keeps_only_the_canary_entries(self):
        out = tb.tidy(STOCK)
        labels = [l[6:] for l in out.splitlines() if l.startswith("label ")]
        self.assertEqual(labels, ["canary", "canary-wifi"])

    def test_marks_only_the_wifi_entry(self):
        out = tb.tidy(STOCK)
        wifi = out.split("label canary-wifi")[1]
        tether = out.split("label canary-wifi")[0].split("label canary")[1]
        self.assertIn(tb.MARK, wifi)
        self.assertNotIn(tb.MARK, tether)

    def test_header_and_default_kept(self):
        out = tb.tidy(STOCK)
        self.assertIn("timeout 50", out)
        self.assertIn("default canary-wifi", out)

    def test_overlays_untouched(self):
        out = tb.tidy(STOCK)
        self.assertIn("fdtoverlays /overlays/a.dtbo /overlays/b.dtbo", out)

    def test_idempotent(self):
        once = tb.tidy(STOCK)
        self.assertEqual(tb.tidy(once), once)
        self.assertEqual(once.count(tb.MARK), 1)

    def test_default_moved_when_it_pointed_at_a_removed_entry(self):
        out = tb.tidy(STOCK.replace("default canary-wifi", "default microSD (default)"))
        self.assertIn("default canary-wifi", out)

    def test_refuses_without_both_entries(self):
        with self.assertRaises(tb.TidyError):
            tb.tidy(STOCK.replace("label canary-wifi", "label other"))
        with self.assertRaises(tb.TidyError):
            tb.tidy(STOCK.replace("label canary\n", "label other\n"))


if __name__ == "__main__":
    unittest.main()
