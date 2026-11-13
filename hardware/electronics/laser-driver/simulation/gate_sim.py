#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Checks the proposed AC-coupled PLUS gate (gate_test.cir, issue #43) through the ngspice library inside the KiCad Flatpak.
The buffer is an ideal Schmitt trigger with separate rising (VTP) and falling (VTN) thresholds.

    python3 gate_sim.py            detailed checks (R = 8.7 kohm, C = 1 nF, VTP 2.45 V, VTN 1.65 V), then the corner tables
    python3 gate_sim.py 8.7k 1n    the detailed checks only, for one R and C

Detailed checks: output pulse width against PLUS width, PLUS held high, a PLUS that toggles quickly, recovery after a pulse.
Corner tables: the held-high limit and whether a PLUS pulse still triggers and passes, over R +/-5 %, C +/-10 % and the
thresholds of two buffer options, with the stuck-high pulse compared against the single-pulse limit (11 mW peak assumed).
Thresholds are the 74LVC1G17 datasheet (Diodes Inc., DS35124 Rev. 8-2, electrical characteristics) at VCC 4.5 V and 5.5 V
for the 5 V option and at VCC 3 V for the 3.3 V option (indicative: 3.3 V is not listed).

Needs the KiCad Flatpak (org.kicad.KiCad) and python3 on the host. The buffer is ideal, so the numbers show the behaviour
of the circuit idea, not of a real part. Progress goes to stderr.
"""
import math, os, subprocess, sys, tempfile
from run_sim import NG

HERE = os.path.dirname(os.path.abspath(__file__))
N_RUNS = 0
P_PEAK = 11e-3          # W, measured peak optical power at 52 mA (#42, +/-20 %)
LAG = 0.76e-6           # s, the current pulse is this much longer than PLUS (README, bench)
VTP_NOM, VTN_NOM = 2.45, 1.65

def num(s):
    return float(s.replace("k", "e3").replace("n", "e-9").replace("u", "e-6").replace("p", "e-12"))

def sim(R, C, VTP, VTN, src, tstop):
    """Returns (t, out, plus) lists."""
    global N_RUNS
    N_RUNS += 1
    print("  run %d: R=%.0f C=%.3g VTP=%.2f VTN=%.2f ..." % (N_RUNS, R, C, VTP, VTN), file=sys.stderr, flush=True)
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        net = open(os.path.join(HERE, "gate_test.cir")).read()
        for k, v in (("{R}", "%g" % R), ("{C}", "%g" % C), ("{VTP}", "%g" % VTP), ("{VTN}", "%g" % VTN), ("{SRC}", src), ("{TSTOP}", "%g" % tstop)):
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

def pulse(width):
    return "PULSE(0 3.3 10u 20n 20n %g 1)" % width

HELD = "PULSE(0 3.3 10u 20n 20n 1 2)"

def first_width(R, C, VTP, VTN, src, tstop):
    t, o, p = sim(R, C, VTP, VTN, src, tstop)
    w = widths(t, o, 2.5)
    return w[0] if w else 0.0

def detailed(R, C):
    a = (VTP_NOM, VTN_NOM)
    print("Gate with R = %.2f kohm, C = %.3g nF (RC = %.1f us); buffer VTP %.2f V, VTN %.2f V; PLUS 3.3 V through 40 ohm" % (R / 1e3, C * 1e9, R * C * 1e6, *a))
    print("\n1. Output pulse width against PLUS width (single pulse)")
    print("   PLUS width   output width")
    for w in (0.5e-6, 1e-6, 3e-6, 5e-6, 8e-6, 12e-6, 50e-6):
        ow = first_width(R, C, *a, pulse(w), 10e-6 + w + 60e-6)
        print("   %5.1f us     %5.2f us%s" % (w * 1e6, ow * 1e6, "   (cut off)" if ow < w - 0.2e-6 else ""))
    print("\n2. PLUS held high (stuck)")
    t, o, p = sim(R, C, *a, HELD, 300e-6)
    w = widths(t, o, 2.5)
    late = [x for tt, x in zip(t, o) if tt > 10e-6 + 5 * R * C]
    print("   output pulses: %s; highest output after 5 RC: %.4f V" % (", ".join("%.2f us" % (x * 1e6) for x in w), max(late)))
    print("\n3. PLUS toggling quickly (50 % duty, run for 0.6 ms; output duty measured over the last 0.4 ms)")
    print("   frequency   PLUS duty   output duty   output vs PLUS")
    for f, wid in ((10e3, 50e-6), (100e3, 5e-6), (1e6, 0.5e-6)):
        src = "PULSE(0 3.3 10u 20n 20n %g %g)" % (wid, 1 / f)
        t, o, p = sim(R, C, *a, src, 0.6e-3)
        sel = [(x, y) for tt, x, y in zip(t, o, p) if tt > 0.2e-3]
        duty_o = sum(1 for x, _ in sel if x > 2.5) / len(sel)
        duty_p = sum(1 for _, y in sel if y > 1.65) / len(sel)
        print("   %7.0f kHz    %4.0f %%       %5.1f %%        %.2f" % (f / 1e3, duty_p * 100, duty_o * 100, duty_o / duty_p))
    print("\n4. Recovery: two 3 us pulses with a gap between them; width of the second output pulse")
    print("   gap        second pulse")
    for g in (3e-6, 5e-6, 10e-6, 20e-6, 50e-6, 200e-6):
        a0, b0 = 10e-6, 10e-6 + 3e-6 + g
        src = "PWL(0 0 %g 0 %g 3.3 %g 3.3 %g 0 %g 0 %g 3.3 %g 3.3 %g 0)" % (a0, a0 + 20e-9, a0 + 3e-6, a0 + 3e-6 + 20e-9, b0, b0 + 20e-9, b0 + 3e-6, b0 + 3e-6 + 20e-9)
        t, o, p = sim(R, C, *a, src, b0 + 3e-6 + 60e-6)
        w = widths(t, o, 2.5)
        print("   %5.0f us    %s" % (g * 1e6, ("%.2f us" % (w[1] * 1e6)) if len(w) > 1 else "no second pulse"))

def limit_J(t):
    return 7.7e-8 if t <= 5e-6 else 7.0e-4 * t ** 0.75

# (VTP, VTN) corners per option: the longest-limit corner, the shortest-limit corner, and the worst corner for triggering.
# Each respects the datasheet's VTP range, VTN range and hysteresis range at its supply.
OPTIONS = {
    "74LVC1G17 on 5 V (4.5 to 5.5 V)": dict(
        longest=(2.16, 1.21), shortest=(2.95, 2.35), trigger=(3.33, 2.35), vtn_max=2.35),
    "74LVC1G17 on 3.3 V (3 V row, indicative)": dict(
        longest=(1.50, 0.80), shortest=(1.65, 1.30), trigger=(2.00, 1.30), vtn_max=1.30),
}

def corner_table():
    C = 1e-9
    for name, o in OPTIONS.items():
        print("\n%s: VTP/VTN corners  longest %s  shortest %s  worst trigger %s" % (name, o["longest"], o["shortest"], o["trigger"]))
        nominal_vtn = 0.5 * (o["longest"][1] + o["shortest"][1])
        # R for a 6 us nominal limit, and R sized so the shortest corner still passes 5 us
        R6 = 6e-6 / (C * math.log(3.3 / nominal_vtn))
        R5 = 5.1e-6 / (0.95 * 0.9 * C * math.log(3.3 / o["vtn_max"]))
        print("   R         held-high limit   energy at the longest   3 us PLUS (shortest)  5 us PLUS (shortest)  triggers at VTP max?")
        for R in (R6, R5):
            lo = first_width(R * 0.95, C * 0.9, *o["shortest"], HELD, 200e-6)
            hi = first_width(R * 1.05, C * 1.1, *o["longest"], HELD, 300e-6)
            e = P_PEAK * (hi + LAG)
            w3 = first_width(R * 0.95, C * 0.9, *o["shortest"], pulse(3e-6), 80e-6)
            w5 = first_width(R * 0.95, C * 0.9, *o["shortest"], pulse(5e-6), 80e-6)
            tr = first_width(R, C, *o["trigger"], pulse(3e-6), 80e-6)
            print("   %5.1f k    %4.1f to %4.1f us    %5.0f nJ = %3.0f %% of limit   %4.2f us               %4.2f us               %s" %
                  (R / 1e3, lo * 1e6, hi * 1e6, e * 1e9, 100 * e / limit_J(hi + LAG), w3 * 1e6, w5 * 1e6, "yes" if tr > 2.5e-6 else "NO (output %.2f us)" % (tr * 1e6)))

def main():
    if len(sys.argv) == 3:
        detailed(num(sys.argv[1]), num(sys.argv[2])); return
    detailed(8.7e3, 1e-9)
    print("\n5. Corner tables (R +/-5 %, C +/-10 %); the stuck-high pulse is compared with the single-pulse limit at 11 mW peak")
    corner_table()

if __name__ == "__main__":
    main()
