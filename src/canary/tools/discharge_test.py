#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Battery discharge test with a temperature watchdog (issue #25). Runs the real acquisition loop (boost on, PRU triggers, camera
streaming, sensors) with the frames discarded, so nothing is written to the card, and logs a CSV row every INTERVAL seconds:

    utc, uptime_s, phase, battery_mv (mean), battery_min_mv, battery_max_mv, dock_counts, temp_c, pressure_dbar,
    frames, frame_rate_hz, recoveries, cpu_c, load1, mem_free_mb

The battery minimum and maximum come from one reading per second, so a sag under a load step is visible. With --cpu-steps N the
load alternates every N minutes between the camera alone (phase "cam") and the camera plus one busy loop per core (phase
"cam+cpu"); the voltage step between the two phases, repeated through the discharge, gives the cell's loaded resistance against
state of charge. Each line is flushed and synced, so the record survives a power loss; a "# end" line closes a run that
finished, so a log whose last line is not "# end" ended without a stop (power loss), and the next start records that.

The watchdog stops the run (load ended, laser path made safe, board powered off) when the temperature reaches --max-temp, rises
--max-rise above its baseline (the median of the first minute), rises --max-rate within 10 minutes, cannot be read for 90 s,
or when the battery falls below --stop-mv, which backstops the low-battery monitor (battery.py). It does not start while the
board is docked (the dock charges the cell) unless --allow-docked is given.

    python3 discharge_test.py LOG.csv                  # run until stopped, a watchdog rule or the low-battery monitor
    python3 discharge_test.py LOG.csv --duration-h 2   # also stop (without powering off) after 2 hours
"""
import argparse
import os
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import battery  # noqa: E402

DOCK_CHANNEL = 5
DOCKED_COUNTS = 500        # the dock-sense divider reads about 0 with no receiver output and 1000 or more docked
RATE_WINDOW_S = 600
BLIND_S = 90
BASELINE_S = 60
STOP_GRACE_S = 30          # after the stop signal, the load gets this long before the board is made safe regardless
COLUMNS = ("utc", "uptime_s", "phase", "battery_mv", "battery_min_mv", "battery_max_mv", "dock_counts", "temp_c",
           "pressure_dbar", "frames", "frame_rate_hz", "recoveries", "cpu_c", "load1", "mem_free_mb")


class StopRules:
    """Decides from the temperature and battery readings whether the run must stop. update() returns a reason or None."""

    def __init__(self, max_c=45.0, rise_c=5.0, rate_c=3.0, rate_window_s=RATE_WINDOW_S, blind_s=BLIND_S, stop_mv=3250.0):
        self.max_c, self.rise_c, self.rate_c = max_c, rise_c, rate_c
        self.rate_window_s, self.blind_s, self.stop_mv = rate_window_s, blind_s, stop_mv
        self.history = []          # (time, temperature) within the rate window
        self.first = []            # readings of the baseline period
        self.t_first = None
        self.baseline = None
        self.blind_since = None

    def update(self, now, temp_c, battery_mv):
        if battery_mv is not None and battery_mv < self.stop_mv:
            return "battery {:.0f} mV below {:.0f} mV".format(battery_mv, self.stop_mv)
        if temp_c is None:
            self.blind_since = self.blind_since if self.blind_since is not None else now
            if now - self.blind_since >= self.blind_s:
                return "temperature unreadable for {:.0f} s".format(now - self.blind_since)
            return None
        self.blind_since = None
        if self.t_first is None:
            self.t_first = now
        if self.baseline is None:
            self.first.append(temp_c)
            if now - self.t_first >= BASELINE_S and len(self.first) >= 3:
                self.baseline = statistics.median(self.first)
        self.history = [h for h in self.history if now - h[0] <= self.rate_window_s] + [(now, temp_c)]
        if temp_c >= self.max_c:
            return "temperature {:.2f} C at or above {:.1f} C".format(temp_c, self.max_c)
        if self.baseline is not None and temp_c - self.baseline >= self.rise_c:
            return "temperature {:.2f} C is {:.2f} C above the baseline {:.2f} C".format(temp_c, temp_c - self.baseline, self.baseline)
        rise = temp_c - min(h[1] for h in self.history)
        if rise >= self.rate_c:
            return "temperature rose {:.2f} C within {:.0f} s".format(rise, self.rate_window_s)
        return None


def format_row(values):
    """One CSV line from a dict keyed by COLUMNS; a missing value is empty."""
    def cell(key):
        v = values.get(key)
        if v is None:
            return ""
        if isinstance(v, float):
            return "{:.2f}".format(v) if key in ("temp_c", "frame_rate_hz", "cpu_c", "load1") else "{:.3f}".format(v) if key == "pressure_dbar" else "{:.0f}".format(v)
        return str(v)
    return ",".join(cell(k) for k in COLUMNS)


def previous_run_unfinished(path):
    """True if the log holds a run whose last line is not an end marker (power was lost mid-run)."""
    try:
        lines = [ln for ln in Path(path).read_text().splitlines() if ln.strip()]
    except FileNotFoundError:
        return False
    return any(ln.startswith("# start") for ln in lines) and not lines[-1].startswith("# end")


def phase_for(elapsed_s, step_min):
    """'cam' or 'cam+cpu' (the camera alone first, then alternating every step_min minutes); always 'cam' when step_min is 0."""
    if not step_min:
        return "cam"
    return "cam+cpu" if int(elapsed_s // (step_min * 60)) % 2 else "cam"


def utc(now=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


def read_first_line(path):
    try:
        return Path(path).read_text().split()[0]
    except (OSError, IndexError):
        return None


def mem_free_mb():
    try:
        for ln in Path("/proc/meminfo").read_text().splitlines():
            if ln.startswith("MemAvailable:"):
                return int(ln.split()[1]) / 1024.0
    except (OSError, ValueError):
        pass
    return None


class Recorder:
    """Writes the log; every line is flushed and synced."""

    def __init__(self, path):
        new = not os.path.exists(path) or os.path.getsize(path) == 0
        self.f = open(path, "a")
        self.lock = threading.Lock()
        if new:
            self.line(",".join(COLUMNS))

    def line(self, text):
        with self.lock:
            self.f.write(text + "\n")
            self.f.flush()
            os.fsync(self.f.fileno())


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("log", help="CSV file to append to")
    p.add_argument("--interval", type=float, default=10.0, help="seconds between rows (default 10)")
    p.add_argument("--rate", type=float, default=5.0, help="camera rate in Hz (default 5)")
    p.add_argument("--cpu-steps", type=float, default=20.0, metavar="MIN",
                   help="alternate the load every MIN minutes between the camera alone and the camera plus busy loops (0 = camera only; default 20)")
    p.add_argument("--duration-h", type=float, default=0.0, help="stop after this many hours without powering off (0 = no limit)")
    p.add_argument("--max-temp", type=float, default=45.0, help="stop at this temperature in C (default 45)")
    p.add_argument("--max-rise", type=float, default=5.0, help="stop this many C above the baseline (default 5)")
    p.add_argument("--max-rate", type=float, default=3.0, help="stop at this rise in C within 10 minutes (default 3)")
    p.add_argument("--stop-mv", type=float, default=3250.0, help="stop below this battery voltage in mV (default 3250)")
    p.add_argument("--no-poweroff", action="store_true", help="when a rule stops the run, do not power the board off")
    p.add_argument("--allow-docked", action="store_true", help="run while the dock supplies power (the cell charges)")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    cfg = battery.load_config()
    adc = battery.find_adc()
    scale = float((adc / "in_voltage_scale").read_text())

    def dock_counts():
        try:
            return int((adc / "in_voltage{}_raw".format(DOCK_CHANNEL)).read_text())
        except (OSError, ValueError):
            return None

    dock = dock_counts()
    if dock is not None and dock > DOCKED_COUNTS and not args.allow_docked:
        sys.exit("The board is docked (dock-sense {} counts): the cell would charge. Remove the dock supply or use --allow-docked.".format(dock))

    import acquisition
    from camera_lock import CameraBusy, CameraLock
    from hardware import Hardware, safe_state
    from identity import SYSTEM_ID_FILE, read_system_id
    from sensors import make_sampler

    rec = Recorder(args.log)
    if previous_run_unfinished(args.log):
        rec.line("# previous run ended without a stop marker (power lost) before {}".format(utc()))
    try:
        lock = CameraLock("discharge test").acquire()
    except CameraBusy as exc:
        sys.exit("Cannot start: {}".format(exc))
    sampler, bus = make_sampler("/dev/i2c-2", 0.2)
    system_id, _ = read_system_id(SYSTEM_ID_FILE)
    signal.signal(signal.SIGINT, acquisition._handle_stop_signal)
    signal.signal(signal.SIGTERM, acquisition._handle_stop_signal)
    acq = acquisition.Acquisition(Hardware(), "/dev/shm/discharge-test", rate_hz=args.rate, progress_interval=3600, sensors=sampler,
                                  system_id=system_id, status_file=acquisition.STATUS_FILE, write_frame=lambda p, y, d: None,
                                  min_free_bytes=0, disk_free=lambda p: 10 ** 13)
    rules = StopRules(args.max_temp, args.max_rise, args.max_rate, stop_mv=args.stop_mv)
    t_start = time.time()
    state = {"reason": None, "poweroff": False, "ended": threading.Event()}
    burners = []

    rec.line("# start {} rate {} Hz, interval {} s, cpu-steps {} min, stop: {} C, +{} C, +{} C/10 min, {} mV; low-battery monitor shutdown {} mV; dock {}".format(
        utc(t_start), args.rate, args.interval, args.cpu_steps, args.max_temp, args.max_rise, args.max_rate, args.stop_mv,
        cfg["SHUTDOWN_MV"], dock))

    def set_burners(on):
        if on and not burners:
            for _ in range(os.cpu_count() or 1):
                burners.append(subprocess.Popen([sys.executable, "-c", "while True: pass"]))
        elif not on:
            while burners:
                burners.pop().kill()

    def request_stop(reason, poweroff):
        if state["reason"] is None:
            state["reason"], state["poweroff"] = reason, poweroff
            rec.line("# stop {} {}".format(utc(), reason))
            os.kill(os.getpid(), signal.SIGTERM)
            timer = threading.Timer(STOP_GRACE_S, force_safe)
            timer.daemon = True
            timer.start()

    def force_safe():
        if state["ended"].is_set():
            return
        rec.line("# the load did not end within {} s; making the board safe".format(STOP_GRACE_S))
        set_burners(False)
        for ln in safe_state()[0]:
            rec.line("# " + ln)
        if state["poweroff"]:
            subprocess.run(["systemctl", "poweroff"])
        os._exit(1)

    def watch():
        last_frames, last_t, mvs = 0, time.time(), []
        next_row = time.time() + args.interval
        while not state["ended"].is_set():
            time.sleep(1.0)
            now = time.time()
            try:
                mvs.append(battery.volts_from_counts(battery.read_counts(adc), scale, cfg))
            except (OSError, ValueError):
                pass
            p, t, _ = sampler.snapshot(now)
            mv = mvs[-1] if mvs else None
            phase = phase_for(now - t_start, args.cpu_steps)
            if state["ended"].is_set():
                break
            set_burners(phase == "cam+cpu")
            reason = rules.update(now, t, mv)
            if reason:
                request_stop(reason, not args.no_poweroff)
            if args.duration_h and now - t_start >= args.duration_h * 3600:
                request_stop("duration of {} h reached".format(args.duration_h), False)
            if now >= next_row and mvs:
                frames = acq.written
                dc = dock_counts()
                rec.line(format_row({
                    "utc": utc(now), "uptime_s": float(Path("/proc/uptime").read_text().split()[0]), "phase": phase,
                    "battery_mv": sum(mvs) / len(mvs), "battery_min_mv": min(mvs), "battery_max_mv": max(mvs), "dock_counts": dc,
                    "temp_c": t, "pressure_dbar": p, "frames": frames, "frame_rate_hz": (frames - last_frames) / max(now - last_t, 1e-6),
                    "recoveries": acq.recoveries, "load1": os.getloadavg()[0], "mem_free_mb": mem_free_mb(),
                    "cpu_c": (int(read_first_line("/sys/class/thermal/thermal_zone0/temp") or 0) / 1000.0) or None}))
                if dc is not None and dc > DOCKED_COUNTS and not state.get("dock_noted"):
                    state["dock_noted"] = True
                    rec.line("# docked: dock-sense {} counts at {}".format(dc, utc(now)))
                last_frames, last_t, mvs = frames, now, []
                next_row = now + args.interval

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    code = acq.run()
    state["ended"].set()
    thread.join(timeout=5)
    set_burners(False)
    bus.close()
    lock.release()
    rec.line("# end {} {} frames, exit status {}{}".format(utc(), acq.written, code, ", " + state["reason"] if state["reason"] else ""))
    if state["reason"]:
        for ln in safe_state()[0]:
            rec.line("# " + ln)
        if state["poweroff"]:
            rec.line("# powering off {}".format(utc()))
            subprocess.run(["systemctl", "poweroff"])
    return code


if __name__ == "__main__":
    sys.exit(main())
