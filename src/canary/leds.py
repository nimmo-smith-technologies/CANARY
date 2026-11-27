#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The four user LEDs as status lights (issue #35), visible through the acrylic housing. The scheme below is a first
proposal to be adjusted by the owner; the mapping from the instrument's state to a pattern is one pure function
(`patterns`) so it can be changed in one place and is tested without hardware.

    usr1  system alive    the kernel heartbeat (left as it is; this program does not touch it)
    usr2  camera          off: idle; solid: sampling at 2 Hz or faster; one flash per frame when slower;
                          slow blink (1 Hz): starting up, or the camera is in use for something else (a capture, the live preview):
                          after a boot with sampling at boot turned on it blinks from the start of this program until
                          sampling has started, which is the sign that the instrument is ready to deploy
    usr3  WiFi            off: the access point is down; solid: up; fast blink (2 Hz): a client is connected
    usr4  warning         off: all well; slow blink (1 Hz): the battery is low; fast blink (5 Hz): a fault (the camera
                          stalled and was recovered, the storage reserve is reached, a run's state has stopped
                          updating, the PMIC's interrupt thread has crashed so the reed switch does not work, or sampling is not
                          allowed because the board is too warm on the dock: thermal.py); solid: shutting down

DARK_WHILE_SAMPLING=1 in /etc/canary/leds.conf keeps usr2 to usr4 off while sampling (usr1 stays the kernel heartbeat),
for deployments where light inside the housing matters; the warning LED still shows faults.

It reads the same state as the web interface's status page (web/status.py), once a second, and drives the LEDs' `trigger`
(set to none) and `brightness`, blinking them itself 50 times a second: the kernel's `timer` trigger would do it, but
its delay files are created root-only, and this needs no root (the canary user can write the LEDs' trigger and
brightness). The LEDs are returned to their kernel defaults when it stops.

    python3 leds.py                       run
    python3 leds.py --once                print the patterns for the current state and exit
    python3 leds.py --demo                step each LED through its patterns, to see them
    python3 leds.py --battery-mv 3400     pretend the battery reads this (to see the warning)
"""
import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LED_DIR = Path("/sys/class/leds")
NAMES = {2: "beaglebone:green:usr2", 3: "beaglebone:green:usr3", 4: "beaglebone:green:usr4"}
DEFAULT_TRIGGERS = {2: "mmc1", 3: "activity", 4: "none"}      # the stock image's, restored at exit
CONF = "/etc/canary/leds.conf"
LOW_BATTERY_MV = 3600          # the warning level of the battery monitor (battery.py WARN_MV)
POLL_S = 1.0
FRAME_POLL_S = 0.1             # how often the frame counter is read to flash once per frame
STATE_FILE = "/dev/shm/canary-acquisition.json"
AUTOSTART_FILE = "/dev/shm/canary-autostart.json"      # written by the web service (web/app.py)
AUTOSTART_STALE_S = 60.0       # a "waiting" older than this is not believed (the wait is 10 s)
FLASH_S = 0.12
SOLID_AT_HZ = 2.0              # sampling at this rate or faster: solid rather than a flash per frame

OFF, ON = ("off",), ("on",)
SLOW, FAST, VERY_FAST = ("blink", 500, 500), ("blink", 250, 250), ("blink", 100, 100)     # on, off in ms
PER_FRAME = ("flash-per-frame",)


def patterns(st, dark_while_sampling=False):
    """{led number: pattern} for a status dict as the status page gets it (web/status.py)."""
    a = st.get("acquisition") or {}
    wifi = st.get("wifi")
    sampling = bool(a.get("running"))
    out = {}
    # camera
    if sampling and a.get("frames") == 0:
        out[2] = SLOW                              # the camera is starting: no frame has arrived yet
    elif sampling:
        out[2] = ON if (a.get("target_hz") or 0) >= SOLID_AT_HZ else PER_FRAME
    elif st.get("camera_busy") or (st.get("autostart") or {}).get("state") == "waiting":
        out[2] = SLOW
    else:
        out[2] = OFF
    # WiFi
    out[3] = OFF if not wifi else (FAST if wifi.get("clients") else ON)
    # warning
    fault = (bool(a.get("stale")) or bool(a.get("recoveries")) or (st.get("capacity") or {}).get("frames") == 0
             or st.get("pmic_irq") == "dead" or bool((st.get("thermal") or {}).get("blocked")))
    battery = st.get("battery_mv")
    if st.get("shutting_down"):
        out[4] = ON
    elif fault:
        out[4] = VERY_FAST
    elif battery is not None and battery < LOW_BATTERY_MV:
        out[4] = SLOW
    else:
        out[4] = OFF
    if dark_while_sampling and sampling:
        out[2] = out[3] = OFF
        if out[4] != VERY_FAST and out[4] != ON:
            out[4] = OFF
    return out


class Led:
    def __init__(self, number, base=LED_DIR):
        self.number = number
        self.path = Path(base) / NAMES[number]
        self.current = None
        self._frame_mode = False
        self._flash_until = 0.0
        self._lit = None
        self._next_toggle = 0.0

    def _write(self, name, value):
        (self.path / name).write_text(str(value))

    def _light(self, on):
        if on != self._lit:
            self._lit = on
            self._write("brightness", 1 if on else 0)

    def apply(self, pattern, now=0.0):
        """Set the pattern (written only when it changes). A blink is carried by tick(); PER_FRAME is off until flash()."""
        self._frame_mode = pattern == PER_FRAME
        if self._frame_mode:
            pattern = OFF
        if pattern == self.current:
            return
        if self.current is None:
            self._write("trigger", "none")
        self.current = pattern
        if pattern[0] == "blink":
            self._light(True)
            self._next_toggle = now + pattern[1] / 1000.0
        else:
            self._light(pattern == ON)

    def flash(self, now):
        if self._frame_mode and self.current == OFF:
            self._light(True)
            self._flash_until = now + FLASH_S

    def tick(self, now):
        if self.current is not None and self.current[0] == "blink" and now + 1e-6 >= self._next_toggle:
            on = not self._lit
            self._light(on)
            self._next_toggle += (self.current[1] if on else self.current[2]) / 1000.0     # from the schedule, so it does not drift
        if self._flash_until and now >= self._flash_until:
            self._flash_until = 0.0
            self._light(False)

    def restore(self):
        try:
            self._write("trigger", DEFAULT_TRIGGERS[self.number])
        except OSError:
            pass


def load_config(path=CONF):
    cfg = {"DARK_WHILE_SAMPLING": "0"}
    try:
        for line in Path(path).read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, _, v = line.partition("=")
                cfg[k.strip()] = v.strip()
    except OSError:
        pass
    return cfg


class Leds:
    def __init__(self, collector, base=LED_DIR, dark_while_sampling=False, battery_mv=None, clock=time.time,
                 state_file=STATE_FILE, autostart_file=AUTOSTART_FILE):
        self.collector = collector
        self.state_file = state_file
        self.autostart_file = autostart_file
        self.leds = {n: Led(n, base) for n in NAMES}
        self.dark = dark_while_sampling
        self.battery_override = battery_mv
        self.clock = clock
        self._dir = None
        self._mtime = None

    def step(self):
        """One look at the instrument's state; returns the patterns set."""
        st = dict(self.collector.collect())
        try:
            auto = json.loads(Path(self.autostart_file).read_text())
            if auto.get("state") == "waiting" and self.clock() - os.stat(self.autostart_file).st_mtime > AUTOSTART_STALE_S:
                auto = None                 # the web service went away while waiting: do not blink for ever
            if auto:
                st["autostart"] = auto
        except (OSError, ValueError, AttributeError):
            pass
        if self.battery_override is not None:
            st["battery_mv"] = self.battery_override
        now = self.clock()
        pats = patterns(st, self.dark)
        for n, led in self.leds.items():
            led.apply(pats[n], now)
            led.tick(now)
        folder = (st.get("acquisition") or {}).get("output_dir")
        if folder != self._dir:
            self._dir, self._mtime = folder, None
        return pats

    def per_frame(self):
        return self.leds[2]._frame_mode

    def look_for_frames(self):
        """Flash usr2 if the run has written a frame since the last look: the run's folder changes when a frame file is
        written (the state file is only published every 2 s, so it cannot show each frame)."""
        if self._dir is None:
            try:
                self._dir = json.loads(Path(self.state_file).read_text()).get("output_dir")
            except (OSError, ValueError):
                return
        try:
            mtime = os.stat(self._dir).st_mtime_ns
        except (OSError, TypeError):
            return
        if self._mtime is not None and mtime != self._mtime:
            self.leds[2].flash(self.clock())
        self._mtime = mtime

    def tick(self):
        now = self.clock()
        for led in self.leds.values():
            led.tick(now)

    def restore(self):
        for led in self.leds.values():
            led.restore()


def describe(p):
    return p[0] if p[0] != "blink" else "blink {} ms on / {} ms off".format(p[1], p[2])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true", help="print the patterns for the current state and exit")
    ap.add_argument("--demo", action="store_true", help="show each pattern on each LED for 3 s, then restore")
    ap.add_argument("--battery-mv", type=float, default=None, help="pretend the battery reads this")
    ap.add_argument("--config", default=CONF)
    args = ap.parse_args()
    from web.status import StatusCollector
    dark = load_config(args.config).get("DARK_WHILE_SAMPLING") == "1"
    from thermal import ThermalGuard
    from web.status import RtcTempReader
    rtc = RtcTempReader()
    collector = StatusCollector(sensor_reader=None, rtc_reader=rtc)
    collector.thermal_guard = ThermalGuard(read_board=lambda: rtc.read()[0], read_mv=lambda: collector.battery_reader.read()[0])
    leds = Leds(collector, dark_while_sampling=dark, battery_mv=args.battery_mv)
    if args.once:
        for n, p in leds.step().items():
            print("usr{}: {}".format(n, describe(p)))
        leds.restore()
        return
    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    signal.signal(signal.SIGINT, lambda *a: stop.append(1))
    try:
        if args.demo:
            for p in (ON, SLOW, FAST, VERY_FAST, OFF):
                for led in leds.leds.values():
                    led.apply(p)
                print("all three LEDs:", describe(p), flush=True)
                time.sleep(3)
            return
        print("status LEDs running (dark while sampling: {})".format(dark), flush=True)
        next_look = next_frames = 0.0
        while not stop:
            now = time.time()
            if now >= next_look:
                leds.step()
                next_look = now + POLL_S
            if leds.per_frame() and now >= next_frames:
                leds.look_for_frames()
                next_frames = now + FRAME_POLL_S
            leds.tick()
            time.sleep(0.02)
    finally:
        leds.restore()


if __name__ == "__main__":
    main()
