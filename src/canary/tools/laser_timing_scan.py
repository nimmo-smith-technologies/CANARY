#!/usr/bin/env python3
"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Finds when the camera's exposure starts after its trigger, and how steady that is, using the laser pulse as the probe.

The camera trigger firmware pulses the laser a set offset after each camera trigger. With a short camera exposure, a frame only
shows the laser if the pulse falls inside the exposure window, so sweeping the offset and plotting the frame brightness against it
gives a box: it rises where the pulse starts to enter the window and falls where it leaves. With a pulse of width w, a window that
starts d after the trigger and lasts E, the brightness is halfway up at offset d - w/2 and halfway down at d + E - w/2, so
d = (rising half-point) + w/2 and E = falling half-point - rising half-point. The frame-to-frame jitter of d shows up as the spread of
the brightness on the slopes, where brightness changes by (peak - dark)/w per microsecond of timing.

The laser must shine on the sensor (lens off, the fibre pointed at it, the room dark). Needs the camera free: it takes the camera
lock, switches the boost on, runs the camera trigger firmware for each step with the laser timing patched in, and puts everything
back (PWM zero, PRU parked, boost off) on the way out. Run on the board, as the canary user:

    python3 tools/laser_timing_scan.py --exposure-us 100 --pulse-us 5 --laser-duty 40 --start-us 12 --stop-us 1500 --step-us 20

then repeat with a finer step around each half-point. Results are printed as they come and written to a CSV file.
"""
import argparse
import csv
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import camera_lock  # noqa: E402
import hardware  # noqa: E402


def _crossing(x0, y0, x1, y1, level):
    return x0 if y1 == y0 else x0 + (level - y0) * (x1 - x0) / (y1 - y0)


def estimate_window(offsets, means, pulse_us, dark=None):
    """From brightness against laser offset: the dark level, the peak, the offsets where the brightness is halfway up and
    down, and from them the exposure window's start d and length E (microseconds after the trigger's rising edge). Values
    that cannot be found are None."""
    pts = sorted((o, m) for o, m in zip(offsets, means) if m is not None and not math.isnan(m))
    out = {"dark": None, "peak": None, "rise50": None, "fall50": None, "start_us": None, "length_us": None}
    if len(pts) < 3:
        return out
    ys = [m for _, m in pts]
    peak = max(ys)
    dark = min(ys) if dark is None else dark
    out["dark"], out["peak"] = dark, peak
    if peak - dark <= 0:
        return out
    half = dark + (peak - dark) / 2.0
    above = [m >= half for _, m in pts]
    first = above.index(True)
    last = len(pts) - 1 - above[::-1].index(True)
    if first > 0:
        (x0, y0), (x1, y1) = pts[first - 1], pts[first]
        out["rise50"] = _crossing(x0, y0, x1, y1, half)
    if last < len(pts) - 1:
        (x0, y0), (x1, y1) = pts[last], pts[last + 1]
        out["fall50"] = _crossing(x0, y0, x1, y1, half)
    if out["rise50"] is not None:
        out["start_us"] = out["rise50"] + pulse_us / 2.0
    if out["rise50"] is not None and out["fall50"] is not None:
        out["length_us"] = out["fall50"] - out["rise50"]
    return out


def estimate_jitter_us(means, stds, pulse_us, dark, peak):
    """The timing jitter implied by the spread of the brightness on the slopes (between 20 % and 80 % of the way from dark to
    peak): std / ((peak - dark) / pulse). It includes the laser's own power noise, so it is an upper bound. None if no step
    lies on a slope."""
    span = peak - dark
    if span <= 0:
        return None
    vals = [s / span * pulse_us for m, s in zip(means, stds)
            if s is not None and 0.2 <= (m - dark) / span <= 0.8]
    return statistics.median(vals) if vals else None


def frame_mean(frame):
    """Mean brightness (0 to 255) of a raw YUYV frame."""
    y = frame[0::2]
    return sum(y) / len(y)


def measure_step(hw, patched, base, offset_us, pulse_us, duty, frames, discard, say):
    """One step of the scan: switch the camera supply off and on, set the camera up, start the trigger firmware with this laser
    offset and then the laser PWM, start the stream, and return (mean of the frame means, their std, frames kept). The camera
    does not resume delivering frames after the triggers have been restarted under it, so each step uses the same
    start-up path as the acquisition loop."""
    hw.stop_stream()
    hw.triggers_stop()  # PWM to zero, PRU parked
    if not hw.power_cycle_camera():
        return None, None, 0
    hw.camera_setup()
    hardware.patch_laser_timing(base, patched, offset_us, pulse_us)
    hw.pru.firmware = str(patched)
    hw.triggers_start()
    if duty > 0:
        hw.laser_set(duty)
        time.sleep(0.05)  # the PWM's filter on the driver board settles in about 10 ms
    hw.start_stream()
    return read_means(hw, frames, discard)


def read_means(hw, frames, discard, timeout_s=40.0):
    """(mean of the frame means, their std, frames kept): the first `discard` frames are thrown away (the camera reads a few
    levels high just after it starts), then `frames` are kept. Gives up after timeout_s."""
    means = []
    got = 0
    end = time.time() + timeout_s
    while len(means) < frames and time.time() < end:
        f = hw.read_frame(3.0)
        if f is None:
            continue
        got += 1
        if got > discard:
            means.append(frame_mean(f))
    if not means:
        return None, None, 0
    return statistics.fmean(means), (statistics.stdev(means) if len(means) > 1 else 0.0), len(means)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--exposure-us", type=float, default=hardware.EXPOSURE_MIN_US, help="camera exposure (default the minimum, %(default)g)")
    p.add_argument("--gain", type=int, default=hardware.GAIN_DEFAULT, help="camera gain, 0 to 100 (default %(default)d)")
    p.add_argument("--pulse-us", type=float, default=hardware.LASER_PULSE_US, help="laser pulse width (default %(default)g)")
    p.add_argument("--laser-duty", type=float, default=40.0, help="laser PWM duty, percent (default %(default)g; 0 to " + "%g)" % hardware.LASER_MAX_DUTY_PERCENT)
    p.add_argument("--start-us", type=float, default=hardware.LASER_OFFSET_MIN_US)
    p.add_argument("--stop-us", type=float, default=1500.0)
    p.add_argument("--step-us", type=float, default=20.0)
    p.add_argument("--frames", type=int, default=10, help="frames per step (default %(default)d)")
    p.add_argument("--discard", type=int, default=3, help="frames thrown away at the start of each step (default %(default)d)")
    p.add_argument("--exposure-sweep", default=None, metavar="US,US,...",
                   help="instead of the laser scan: the brightness at each of these exposures (microseconds, comma-separated), "
                        "with the laser off, to see whether the exposure setting changes the brightness (needs a steady light)")
    p.add_argument("--out", default=None, help="CSV file (default laser_timing_scan_<time>.csv in the current directory)")
    args = p.parse_args()
    if not 0.0 <= args.laser_duty <= hardware.LASER_MAX_DUTY_PERCENT:
        p.error("--laser-duty must be between 0 and %g" % hardware.LASER_MAX_DUTY_PERCENT)
    if not hardware.EXPOSURE_MIN_US <= args.exposure_us <= hardware.EXPOSURE_MAX_US:
        p.error("--exposure-us must be between {} and {}".format(hardware.EXPOSURE_MIN_US, hardware.EXPOSURE_MAX_US))
    if args.step_us <= 0 or args.stop_us < args.start_us:
        p.error("need step > 0 and stop >= start")
    sweep = None
    if args.exposure_sweep:
        try:
            sweep = [float(x) for x in args.exposure_sweep.split(",")]
        except ValueError:
            p.error("--exposure-sweep needs numbers separated by commas")
        if any(not hardware.EXPOSURE_MIN_US <= x <= hardware.EXPOSURE_MAX_US for x in sweep):
            p.error("every exposure must be between {} and {} us".format(hardware.EXPOSURE_MIN_US, hardware.EXPOSURE_MAX_US))
    pulse = hardware.check_laser_timing(args.start_us, args.pulse_us)[1]
    offsets = []
    o = args.start_us
    while o <= args.stop_us + 1e-9:
        offsets.append(round(o, 3))
        o += args.step_us
    out = Path(args.out or "laser_timing_scan_{}.csv".format(time.strftime("%Y%m%dT%H%M%S")))
    patched = Path(tempfile.gettempdir()) / "canary-fw" / "camera_trigger_laser.out"
    say = print
    results = []
    with camera_lock.CameraLock("laser timing scan"):
        hw = hardware.Hardware(exposure_us=args.exposure_us, gain=args.gain)
        base = hw.pru.default_firmware
        try:
            say("camera on, exposure {:g} us, pulse {:g} us, laser duty {:g} %, {} steps from {:g} to {:g} us".format(
                args.exposure_us, pulse, args.laser_duty, len(offsets), offsets[0], offsets[-1]))
            hw.boost_on()
            if not hw.wait_camera(30):
                say("the camera did not appear")
                return 2
            hw.camera_setup()
            hw.start_stream()
            if sweep is not None:
                hw.triggers_start()  # laser PWM stays at zero
                say("{:>12} {:>9} {:>8} {:>3}".format("exposure_us", "mean", "std", "n"))
                for e in sweep:
                    hw.camera.set_exposure_us(e)
                    m, s_, n = read_means(hw, args.frames, args.discard + 2)
                    say("{:>12g} {:>9} {:>8} {:>3}".format(e, "none" if m is None else "{:.3f}".format(m),
                                                           "none" if s_ is None else "{:.3f}".format(s_), n))
                return 0
            m, s, n = measure_step(hw, patched, base, hardware.LASER_OFFSET_US, pulse, 0.0, args.frames, args.discard, say)
            dark = m
            say("dark level (laser current zero): {} (std {}, {} frames)".format(
                None if m is None else round(m, 3), None if s is None else round(s, 3), n))
            say("{:>10} {:>9} {:>8} {:>3}".format("offset_us", "mean", "std", "n"))
            for off in offsets:
                m, s, n = measure_step(hw, patched, base, off, pulse, args.laser_duty, args.frames, args.discard, say)
                results.append((off, m, s, n))
                say("{:>10g} {:>9} {:>8} {:>3}".format(off, "none" if m is None else "{:.3f}".format(m),
                                                       "none" if s is None else "{:.3f}".format(s), n))
        finally:
            try:
                hw.stop_stream()
            except Exception:
                pass
            hw.triggers_stop()
            hw.laser_pwm.zero()
            hw.boost_off()
            say("camera, laser current and triggers switched off")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["offset_us", "mean", "std", "frames", "exposure_us", "pulse_us", "laser_duty_pct", "dark"])
        for off, m, s, n in results:
            w.writerow([off, m, s, n, args.exposure_us, pulse, args.laser_duty, dark])
    est = estimate_window([r[0] for r in results], [r[1] for r in results], pulse, dark=dark)
    say("wrote {}".format(out))
    say("estimate: dark {} peak {} rise half-point {} us fall half-point {} us".format(
        est["dark"], est["peak"], est["rise50"], est["fall50"]))
    say("exposure window starts about {} us after the trigger and lasts about {} us".format(est["start_us"], est["length_us"]))
    jit = estimate_jitter_us([r[1] for r in results if r[1] is not None], [r[2] for r in results if r[1] is not None],
                             pulse, est["dark"], est["peak"]) if est["peak"] is not None else None
    say("jitter on the slopes (upper bound, includes laser noise): {}".format("not found" if jit is None else "{:.2f} us".format(jit)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
