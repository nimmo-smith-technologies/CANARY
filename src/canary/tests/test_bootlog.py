# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the boot log (bootlog.py). Run from src/canary: python3 -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bootlog  # noqa: E402


def fake_proc(root, interrupts, comms):
    """A /proc with an interrupts file and one numbered directory per entry of comms."""
    root = Path(root)
    (root / "interrupts").write_text(interrupts)
    for pid, comm in comms.items():
        (root / str(pid)).mkdir()
        (root / str(pid) / "comm").write_text(comm + "\n")
    return str(root)


PMIC_IRQ = "           CPU0\n 27:  1  GICv3 256 Level     tps65219_irq\n 28:  0  tps65219_irq   0 Edge      LDO3_SCG\n"


class PmicIrqThreadTests(unittest.TestCase):
    def test_a_running_thread_is_ok_and_a_missing_one_is_dead(self):
        with tempfile.TemporaryDirectory() as d:
            proc = fake_proc(d, PMIC_IRQ, {1: "systemd", 103: "irq/27-tps65219_irq", 104: "kworker/0:1"})
            self.assertEqual(bootlog.pmic_irq_state(proc), "ok")
        with tempfile.TemporaryDirectory() as d:
            proc = fake_proc(d, PMIC_IRQ, {1: "systemd", 104: "kworker/0:1", 105: "irq/57-other"})
            self.assertEqual(bootlog.pmic_irq_state(proc), "dead")           # the interrupt exists but its thread has gone (#39)

    def test_a_board_without_that_pmic_or_with_no_proc_is_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(bootlog.pmic_irq_state(fake_proc(d, "           CPU0\n 10:  5  GICv3  timer\n", {1: "systemd"})))
        self.assertIsNone(bootlog.pmic_irq_state("/nonexistent"))

    def test_the_boot_record_carries_it(self):
        with mock.patch.object(bootlog, "pmic_irq_state", return_value="dead"):
            self.assertEqual(bootlog.pmic_irq_lines(), ["pmic_irq_thread=dead"])
        with mock.patch.object(bootlog, "pmic_irq_state", return_value=None):
            self.assertEqual(bootlog.pmic_irq_lines(), ["pmic_irq_thread=NA"])


class FakeBus:
    def __init__(self, regs=None, fail=None):
        self.regs, self.fail, self.closed = regs or {}, fail, False

    def transfer(self, addr, write=b"", read=0):
        if self.fail:
            raise self.fail
        if read == 19:  # the RTC registers 0x00-0x12
            return bytes(self.regs.get(i, 0) for i in range(19))
        return bytes([self.regs.get(write[0], 0)])

    def close(self):
        self.closed = True


class DecodeTests(unittest.TestCase):
    def test_power_up_status_matches_the_values_seen_on_the_board(self):
        self.assertEqual(bootlog.decode_power_up(0x58), "src=button/EN state=ACTIVE retry=0 from_off=0")
        self.assertEqual(bootlog.decode_power_up(0x98), "src=first-supply-detect state=ACTIVE retry=0 from_off=0")
        self.assertEqual(bootlog.decode_power_up(0x99), "src=first-supply-detect state=ACTIVE retry=0 from_off=1")

    def test_a_pmic_that_gave_up_retrying_shows_initialize_and_retry_3(self):
        self.assertEqual(bootlog.decode_power_up(0x0E), "src=none state=INITIALIZE retry=3 from_off=0")

    def test_fault_flags_are_named_in_register_order(self):
        regs = {0x2F: 0b00001000, 0x2C: 0b00010100, 0x30: 0b00000000, 0x33: 0b00000100}
        # BUCK1_UV, LDO4_OC and LDO3_UV; INT_PB bit 2 is only the live pin level, not a flag
        self.assertEqual(bootlog.decode_flags(regs), ["LDO4_OC", "LDO3_UV", "BUCK1_UV"])

    def test_unnamed_bits_are_still_shown(self):
        self.assertEqual(bootlog.decode_flags({0x32: 0b00000001}), ["INT_TIMEOUT_RV_SD.bit0"])

    def test_rtc_temperature_including_below_zero(self):
        r = bytearray(19)
        r[0x0F], r[0x11], r[0x12] = 0x88, 21, 0x40
        self.assertEqual(bootlog.decode_rtc(bytes(r)), (True, 21.25))
        r[0x0F], r[0x11], r[0x12] = 0x00, 0xFF, 0xC0  # -1 + 0.75
        self.assertEqual(bootlog.decode_rtc(bytes(r)), (False, -0.25))


class LogTests(unittest.TestCase):
    def test_previous_shutdown(self):
        self.assertEqual(bootlog.previous_shutdown(""), "none")
        self.assertEqual(bootlog.previous_shutdown("=== boot A ===\nx=1\n"), "unclean")
        self.assertEqual(bootlog.previous_shutdown("=== boot A ===\n--- clean shutdown B uptime_s=1\n"), "clean")
        self.assertEqual(bootlog.previous_shutdown(
            "=== boot A ===\n--- clean shutdown B\n=== boot C ===\nx=1\n"), "unclean")

    def test_trim_keeps_whole_records_and_the_newest(self):
        rec = lambda i: "=== boot {} ===\n{}\n".format(i, "x" * 100)
        text = "".join(rec(i) for i in range(50))
        out = bootlog.trim_log(text, max_bytes=2000, keep_bytes=1000)
        self.assertTrue(out.startswith("=== boot "))
        self.assertTrue(out.endswith(rec(49)))
        self.assertLessEqual(len(out), 1000)
        self.assertEqual(bootlog.trim_log("short", 2000, 1000), "short")


class CollectorTests(unittest.TestCase):
    def test_pmic_lines(self):
        bus = FakeBus({0x35: 0x98, 0x2F: 0b00001000, 0x20: 0xDE, 0x24: 0x7F})
        lines = bootlog.pmic_lines(lambda path: bus)
        self.assertIn("pmic_power_up=0x98 (src=first-supply-detect state=ACTIVE retry=0 from_off=0)", lines)
        self.assertIn("pmic_faults=BUCK1_UV", lines)
        self.assertIn("pmic_config=MFP_2_CONFIG:0xde INT_MASK_UV:0x7f", lines)
        self.assertTrue(any(ln.startswith("pmic_flag_registers=2B:00 2C:00") for ln in lines))
        self.assertTrue(bus.closed)

    def test_pmic_unreadable_is_reported_not_raised(self):
        self.assertEqual(bootlog.pmic_lines(lambda path: FakeBus(fail=OSError(121, "no ack"))),
                         ["pmic=unreadable ([Errno 121] no ack)"])
        def missing(path):
            raise FileNotFoundError("no such device")
        self.assertEqual(bootlog.pmic_lines(missing), ["pmic=unreadable (no such device)"])

    def test_rtc_lines(self):
        bus = FakeBus({0x0F: 0x00, 0x11: 22, 0x12: 0x80})
        self.assertEqual(bootlog.rtc_lines(lambda path: bus), ["rtc_oscillator_stopped=0", "rtc_temp_c=22.50"])

    def test_thermal_and_usb_from_a_fake_sysfs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, typ, milli in (("thermal_zone0", "main0_thermal", 41200), ("thermal_zone1", "main1_thermal", 40600)):
                (root / name).mkdir()
                (root / name / "type").write_text(typ + "\n")
                (root / name / "temp").write_text("{}\n".format(milli))
            self.assertEqual(bootlog.thermal_lines(str(root)), ["soc_temp_c=main0_thermal:41.2,main1_thermal:40.6"])
            usb = root / "usb"
            for name, cls, vid, pid, product in (("1-1", "00", "2357", "012e", "802.11ac NIC"),
                                                 ("2-1", "ef", "0c45", "6366", "Arducam OV9281 USB Camera"),
                                                 ("usb1", "09", "1d6b", "0002", "xHCI Host Controller")):
                (usb / name).mkdir(parents=True)
                for f, v in (("bDeviceClass", cls), ("idVendor", vid), ("idProduct", pid), ("product", product)):
                    (usb / name / f).write_text(v + "\n")
            self.assertEqual(bootlog.usb_lines(str(usb)),
                             ["usb_devices=2357:012e(802.11ac NIC),0c45:6366(Arducam OV9281 USB Camera)"])

    def test_kernel_lines_count_trouble_and_recoveries(self):
        text = "Oops: 0000\nWARNING: x\nCall trace:\nEXT4-fs (mmcblk1p3): recovery complete\nfine\n"
        run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, text, "")
        self.assertEqual(bootlog.kernel_lines(run), ["kernel_trouble_lines=3", "ext4_journal_recoveries=1"])

    def test_kernel_log_unreadable(self):
        def run(cmd, **kw):
            raise PermissionError("denied")
        self.assertEqual(bootlog.kernel_lines(run), ["kernel_log=unreadable"])


class RecordTests(unittest.TestCase):
    def test_a_boot_record_and_a_clean_shutdown_are_appended_and_read_back(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state", "boot.log")
            bus = FakeBus({0x35: 0x98})
            lines = bootlog.build_record("none", bus_factory=lambda p: bus, clock=lambda: 1_700_000_000)
            self.assertEqual(lines[0], "=== boot 2023-11-14T22:13:20Z ===")
            self.assertEqual(lines[1], "previous_shutdown=none")
            self.assertTrue(any(ln.startswith("pmic_power_up=0x98") for ln in lines))
            self.assertTrue(bootlog.append(path, "\n".join(lines) + "\n"))
            self.assertEqual(bootlog.previous_shutdown(bootlog.read_log(path)), "unclean")
            self.assertEqual(bootlog.main(["stop", "--file", path]), 0)
            self.assertEqual(bootlog.previous_shutdown(bootlog.read_log(path)), "clean")

    def test_a_failing_collector_does_not_stop_the_record(self):
        def boom():
            raise RuntimeError("broken")
        with mock.patch.object(bootlog, "battery_lines", boom):
            lines = bootlog.build_record("clean", bus_factory=lambda p: FakeBus())
        self.assertIn("error=unreadable (broken)", lines)
        self.assertTrue(any(ln.startswith("usb_devices=") for ln in lines))

    def test_an_unwritable_log_does_not_raise(self):
        self.assertFalse(bootlog.append("/proc/nonexistent/boot.log", "x"))


if __name__ == "__main__":
    unittest.main()
