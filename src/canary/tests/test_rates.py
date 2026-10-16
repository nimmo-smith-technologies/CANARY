"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The selectable sampling rates (issue #31): which rates exist, which PRU firmware each uses, and that the
Makefile builds one firmware per rate.
"""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hardware  # noqa: E402

PRU = Path(__file__).resolve().parents[2] / "pru" / "camera_trigger"


class RateTests(unittest.TestCase):
    def test_the_selectable_rates(self):
        self.assertEqual(hardware.RATES_HZ, (5.0, 1.0, 0.5, 0.1))
        for r in hardware.RATES_HZ:
            self.assertEqual(hardware.check_rate(r), r)
        self.assertEqual(hardware.check_rate(0.1 + 1e-12), 0.1)

    def test_any_other_rate_is_refused(self):
        for r in (0, 2, 0.2, 10, -1, 4.9):
            with self.assertRaises(ValueError):
                hardware.check_rate(r)

    def test_each_rate_has_its_own_firmware_file(self):
        pru = hardware.Pru()
        names = {r: pru.firmware_for_rate(r).name for r in hardware.RATES_HZ}
        self.assertEqual(names, {5.0: "camera_trigger.out", 1.0: "camera_trigger_1hz.out", 0.5: "camera_trigger_0p5hz.out",
                                 0.1: "camera_trigger_0p5hz.out"})                    # 0.1 Hz keeps every fifth frame of the 0.5 Hz trigger
        self.assertEqual([hardware.keep_every(r) for r in hardware.RATES_HZ], [1, 1, 1, 5])
        with self.assertRaises(ValueError):
            pru.firmware_for_rate(2.0)

    def test_the_makefile_builds_a_firmware_for_every_slower_rate_with_the_right_period(self):
        make = (PRU / "Makefile").read_text()
        tags = re.search(r"RATE_TAGS := (.*)", make).group(1).split()
        self.assertEqual(sorted(tags), sorted({tag for tag, _ in hardware.RATE_PLAN.values() if tag}))
        for rate, (tag, keep) in hardware.RATE_PLAN.items():
            if tag is None:
                continue
            iterations = int(re.search(r"ITER_{} := (\d+)".format(tag), make).group(1))
            self.assertEqual(iterations * 40, round(1e9 / (rate * keep)), tag)   # 40 ns per loop iteration (src/pru/camera_trigger/main.c)
            self.assertLess(iterations, 2 ** 32)
            self.assertLessEqual(1.0 / (rate * keep), 5.0)                          # the camera delivers nothing at trigger periods over about 5 s

    def test_the_polkit_rule_allows_exactly_the_rate_instances(self):
        rule = (Path(__file__).resolve().parents[2] / "web" / "49-canary-services.rules").read_text()
        pattern = re.search(r"test\(unit\)", rule) and re.search(r"/\^canary-acquisition@\((.*?)\)\\\.service\$/", rule).group(1)
        self.assertEqual(sorted(pattern.split("|")), sorted(["5", "1", "0\\.5", "0\\.1"]))
        self.assertTrue((Path(__file__).resolve().parents[2] / "acquisition" / "canary-acquisition@.service").is_file())

    def test_the_default_period_in_the_firmware_is_5_hz(self):
        c = (PRU / "main.c").read_text()
        self.assertIn("#ifndef PULSE_PERIOD_ITERATIONS", c)
        self.assertIn("200000000u / NS_PER_ITERATION", c)


if __name__ == "__main__":
    unittest.main()
