# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""Tests for the pressure/temperature sensors (issue #30). Run from src/canary:
    python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sensors  # noqa: E402

# Raw values captured from the bench board on 2026-10-07 (room air; the multimeter-free
# check is the readings agreeing with the chips' own earlier output: 901.4 mbar, 19.70 C).
BAR30_PROM = [45057, 29469, 28278, 17688, 18099, 29791, 27118]
BAR30_D1, BAR30_D2 = 4185375, 7657020
TSYS_PROM = [0, 5714, 7338, 15996, 22641, 34146, 1845, 42375]
TSYS_ADC = 9616580


class ConversionTests(unittest.TestCase):
    def test_bar30_prom_checksum(self):
        self.assertEqual(sensors.crc4_ms5837(BAR30_PROM), BAR30_PROM[0] >> 12)

    def test_bar30_pressure_and_temperature(self):
        p, t = sensors.ms5837_30ba(BAR30_PROM, BAR30_D1, BAR30_D2)
        self.assertAlmostEqual(p, 901.3, places=1)
        self.assertAlmostEqual(t, 20.98, places=2)

    def test_bar30_pressure_rises_with_the_raw_pressure_count(self):
        p1, _ = sensors.ms5837_30ba(BAR30_PROM, BAR30_D1, BAR30_D2)
        p2, _ = sensors.ms5837_30ba(BAR30_PROM, BAR30_D1 + 100000, BAR30_D2)
        self.assertGreater(p2, p1)

    def test_tsys01_temperature(self):
        self.assertAlmostEqual(sensors.tsys01_temperature(TSYS_PROM, TSYS_ADC), 19.704, places=3)

    def test_tsys01_prom_checksum(self):
        self.assertEqual(sum((w >> 8) + (w & 255) for w in TSYS_PROM) % 256, 0)


class FakeSensor:
    def __init__(self, values):
        self.values = list(values)
        self.inits = 0

    def init(self):
        self.inits += 1

    def read(self):
        v = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        if isinstance(v, Exception):
            raise v
        return v


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class SamplerTests(unittest.TestCase):
    def make(self, bar, cel, **kw):
        self.clock = FakeClock()
        self.events = []
        return sensors.SensorSampler(bar, cel, clock=self.clock, on_event=self.events.append, **kw)

    def test_snapshot_converts_mbar_to_dbar(self):
        s = self.make(FakeSensor([(1013.2, 21.0)]), FakeSensor([19.7]))
        s.poll_once()
        p, t, age = s.snapshot()
        self.assertAlmostEqual(p, 10.132)
        self.assertAlmostEqual(t, 19.7)
        self.assertEqual(age, 0)

    def test_values_go_stale(self):
        s = self.make(FakeSensor([(1000.0, 21.0)]), FakeSensor([19.7]), max_age=2.0)
        s.poll_once()
        self.clock.t += 5
        self.assertEqual(s.snapshot(), (None, None, None))

    def test_a_failed_sensor_reads_na_and_the_other_continues(self):
        s = self.make(FakeSensor([OSError(121, "no ack")]), FakeSensor([19.7]))
        s.poll_once()
        p, t, age = s.snapshot()
        self.assertIsNone(p)
        self.assertAlmostEqual(t, 19.7)
        self.assertTrue(any("bar30 unavailable" in e for e in self.events))

    def test_failed_sensor_is_initialised_again_after_the_retry_delay(self):
        bar = FakeSensor([OSError(121, "no ack"), (1000.0, 21.0)])
        s = self.make(bar, FakeSensor([19.7]), retry_after=5.0)
        s.poll_once()                       # fails
        self.clock.t += 1; s.poll_once()    # too soon: not tried
        self.assertEqual(bar.inits, 0)
        self.clock.t += 5; s.poll_once()    # retried: re-initialised and read
        self.assertEqual(bar.inits, 1)
        self.assertAlmostEqual(s.snapshot()[0], 10.0)
        self.assertTrue(any("bar30 ok" in e for e in self.events))

    def test_missing_sensor_object_is_ignored(self):
        s = self.make(None, FakeSensor([19.7]))
        s.poll_once()
        self.assertEqual(s.snapshot()[0], None)

    def test_events_are_reported_only_on_change(self):
        s = self.make(FakeSensor([(1000.0, 21.0)]), FakeSensor([19.7]))
        for _ in range(5):
            s.poll_once()
        self.assertEqual(sorted(self.events), ["sensor bar30 ok", "sensor celsius ok"])

    def test_thread_starts_and_stops(self):
        s = sensors.SensorSampler(FakeSensor([(1000.0, 21.0)]), FakeSensor([19.7]), interval=0.01)
        s.start()
        deadline = __import__("time").time() + 2
        while s.snapshot()[0] is None and __import__("time").time() < deadline:
            __import__("time").sleep(0.01)
        s.stop()
        self.assertIsNotNone(s.snapshot()[0])


class FormatTests(unittest.TestCase):
    def test_values(self):
        self.assertEqual(sensors.format_fields(10.1324, 19.7041, 0.126),
                         "pressure_dbar=10.132;temperature_c=19.704;sensor_age_s=0.13")

    def test_missing_values_are_na(self):
        self.assertEqual(sensors.format_fields(None, None, None),
                         "pressure_dbar=NA;temperature_c=NA;sensor_age_s=NA")
        self.assertEqual(sensors.format_fields(None, 19.7, 0.1),
                         "pressure_dbar=NA;temperature_c=19.700;sensor_age_s=0.10")


if __name__ == "__main__":
    unittest.main()
