"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

One-shot reads of the Bar30 and Celsius sensors for the web interface (issue
#27), used only while the acquisition loop is not running (it reads the same I2C
bus continuously). The bus is opened for each read and a lock keeps the page's
polling and a capture from reading at the same time.
"""
import threading

from sensors import MBAR_PER_DBAR, Bar30, Celsius, I2CBus


class SensorReader:
    def __init__(self, bus_path="/dev/i2c-2", bus_factory=I2CBus):
        self.bus_path = bus_path
        self.bus_factory = bus_factory
        self._lock = threading.Lock()

    def read(self):
        """(pressure_dbar, temperature_c); a sensor that does not answer gives None for its value."""
        with self._lock:
            bus = self.bus_factory(self.bus_path)
            try:
                p = t = None
                try:
                    bar = Bar30(bus)
                    bar.init()
                    p = bar.read()[0] / MBAR_PER_DBAR
                except Exception:
                    pass
                try:
                    cel = Celsius(bus)
                    cel.init()
                    t = cel.read()
                except Exception:
                    pass
                return p, t
            finally:
                bus.close()
