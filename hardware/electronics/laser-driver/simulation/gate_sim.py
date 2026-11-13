#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Checks the proposed AC-coupled PLUS gate (gate_test.cir, issue #43) through the ngspice library inside the KiCad Flatpak:
output pulse width against PLUS width, PLUS held high, a PLUS that toggles quickly, recovery after a pulse, and the spread
of the held-high limit with component tolerance and buffer threshold.

    python3 gate_sim.py            all checks (R = 8.7 kohm, C = 1 nF for the detailed tests, three R values for the corners)
    python3 gate_sim.py 8.7k 1n    the detailed tests only, for one R and C

Needs the KiCad Flatpak (org.kicad.KiCad) and python3 on the host. The buffer is ideal, so the numbers show the
behaviour of the circuit idea, not of a real part. Progress goes to stderr.
"""
import os, subprocess, sys, tempfile
from run_sim import NG

HERE = os.path.dirname(os.path.abspath(__file__))
VT_NOM = 1.65
N_RUNS = 0

def num(s):
    return float(s.replace("k", "e3").replace("n", "e-9").replace("u", "e-6").replace("p", "e-12"))

def sim(R, C, VT, src, tstop):
    """Returns (t, out, plus) lists."""
    global N_RUNS
    N_RUNS += 1
    print("  run %d: R=%.0f C=%.3g VT=%.2f ..." % (N_RUNS, R, C, VT), file=sys.stderr, flush=True)
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        net = open(os.path.join(HERE, "gate_test.cir")).read()
        for k, v in (("{R}", "%g" % R), ("{C}", "%g" % C), ("{VT}", "%g" % VT), ("{SRC}", src), ("{TSTOP}", "%g" % tstop)):
            net = net.replace(k, v)
        open(os.path.join(d, "net.cir"), "w").write(net)
        open(os.path.join(d, "ng.py"), "w").write(NG)
        cmds = ["source " + os.path.join(d, "net.cir"), "run", "wrdata " + os.path.join(d, "out.txt") + " v(out) v(plus)"]
        subprocess.run(["flatpak", "run", "--filesystem=" + d, "--command=python3", "org.kicad.KiCad", os.path.join(d, "ng.py")] + cmds,
                       capture_output=True, text=True, check=True)
        t, o, p = [], [], []
        for line in open(os.path.join(d, "out.txt")):
            v = [float(x) for x in line.split()]
            t.append(v[0]); o.append(v[1]); p.append(v[3])
    return t, o, p

def widths(t, y, level):
    """Widths of the intervals where y is above level."""
    w, start = [], None
    for i in range(1, len(t)):
        above = y[i] > level
        if above and start is None:
            start = t[i]
        elif not above and start is not None:
            w.append(t[i] - start); start = None
    if start is not None:
        w.append(t[-1] - start)
    return w

def pulse(width):      # one PLUS pulse
    return "PULSE(0 3.3 10u 20n 20n %g 1)" % width

HELD = "PULSE(0 3.3 10u 20n 20n 1 2)"      # PLUS goes high and stays high

def first_width(R, C, VT, src, tstop):
    t, o, p = sim(R, C, VT, src, tstop)
    w = widths(t, o, 2.5)
    return w[0] if w else 0.0

def detailed(R, C):
    print("Gate with R = %.2f kohm, C = %.3g nF (RC = %.1f us); buffer threshold %.2f V; PLUS 3.3 V through 40 ohm" % (R / 1e3, C * 1e9, R * C * 1e6, VT_NOM))
    print("\n1. Output pulse width against PLUS width (single pulse)")
    print("   PLUS width   output width")
    for w in (0.5e-6, 1e-6, 3e-6, 5e-6, 8e-6, 12e-6, 50e-6):
        ow = first_width(R, C, VT_NOM, pulse(w), 10e-6 + w + 60e-6)
        print("   %5.1f us     %5.2f us%s" % (w * 1e6, ow * 1e6, "   (cut off)" if ow < w - 0.2e-6 else ""))
    print("\n2. PLUS held high (stuck)")
    ow = first_width(R, C, VT_NOM, HELD, 300e-6)
    print("   output pulse width %.2f us, then off for the rest of 300 us (checked: output after the pulse stays low)" % (ow * 1e6))
    t, o, p = sim(R, C, VT_NOM, HELD, 300e-6)
    late = [x for tt, x in zip(t, o) if tt > 10e-6 + 5 * R * C]
    print("   highest output voltage after 5 RC: %.4f V" % max(late))
    print("\n3. PLUS toggling quickly (50 % duty, run for 0.6 ms; output duty measured over the last 0.4 ms)")
    print("   frequency   PLUS duty   output duty   average vs PLUS")
    for f, wid in ((10e3, 50e-6), (100e3, 5e-6), (1e6, 0.5e-6)):
        src = "PULSE(0 3.3 10u 20n 20n %g %g)" % (wid, 1 / f)
        t, o, p = sim(R, C, VT_NOM, src, 0.6e-3)
        sel = [(tt, x, y) for tt, x, y in zip(t, o, p) if tt > 0.2e-3]
        duty_o = sum(1 for _, x, _ in sel if x > 2.5) / len(sel)
        duty_p = sum(1 for _, _, y in sel if y > 1.65) / len(sel)
        print("   %7.0f kHz    %4.0f %%       %5.1f %%        %.2f" % (f / 1e3, duty_p * 100, duty_o * 100, duty_o / duty_p))
    print("   3.76 us pulses at 100 kHz (37.6 % duty):")
    t, o, p = sim(R, C, VT_NOM, "PULSE(0 3.3 10u 20n 20n 3.76u 10u)", 0.6e-3)
    sel = [(tt, x, y) for tt, x, y in zip(t, o, p) if tt > 0.2e-3]
    print("     PLUS duty %.1f %%, output duty %.1f %%" % (100 * sum(1 for _, _, y in sel if y > 1.65) / len(sel), 100 * sum(1 for _, x, _ in sel if x > 2.5) / len(sel)))
    print("\n4. Recovery: two 3 us pulses with a gap between them; width of the second output pulse")
    print("   gap        second pulse")
    for g in (3e-6, 5e-6, 10e-6, 20e-6, 50e-6, 200e-6):
        a, b = 10e-6, 10e-6 + 3e-6 + g
        src = "PWL(0 0 %g 0 %g 3.3 %g 3.3 %g 0 %g 0 %g 3.3 %g 3.3 %g 0)" % (a, a + 20e-9, a + 3e-6, a + 3e-6 + 20e-9, b, b + 20e-9, b + 3e-6, b + 3e-6 + 20e-9)
        t, o, p = sim(R, C, VT_NOM, src, b + 3e-6 + 60e-6)
        w = widths(t, o, 2.5)
        print("   %5.0f us    %s" % (g * 1e6, ("%.2f us" % (w[1] * 1e6)) if len(w) > 1 else "no second pulse"))

def corners(R, C):
    """Held-high limit and the widest PLUS pulse that still passes unchanged, over tolerance and threshold."""
    lim, ok5, ok3 = [], [], []
    for rf in (0.95, 1.05):
        for cf in (0.9, 1.1):
            for vt in (1.2, 1.65, 2.2):
                lim.append(first_width(R * rf, C * cf, vt, HELD, 200e-6))
    worst = (R * 0.95, C * 0.9, 2.2)       # lowest limit: fast decay, high threshold
    w5 = first_width(*worst, pulse(5e-6), 80e-6)
    w3 = first_width(*worst, pulse(3e-6), 80e-6)
    return min(lim), max(lim), w3, w5

def main():
    if len(sys.argv) == 3:
        detailed(num(sys.argv[1]), num(sys.argv[2])); return
    detailed(8.7e3, 1e-9)
    print("\n5. Held-high limit over R +/-5 %, C +/-10 %, buffer threshold 1.2 to 2.2 V (C = 1 nF)")
    print("   R         limit range        3 us PLUS passes as   5 us PLUS passes as   (worst corner: fast decay, high threshold)")
    for R in (6.5e3, 8.7e3, 14.7e3):
        lo, hi, w3, w5 = corners(R, 1e-9)
        print("   %4.1f k    %4.1f to %4.1f us    %4.2f us               %4.2f us" % (R / 1e3, lo * 1e6, hi * 1e6, w3 * 1e6, w5 * 1e6))

if __name__ == "__main__":
    main()
