#!/usr/bin/env python3
# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Runs laser_driver.cir through the ngspice library that ships inside the KiCad Flatpak (no other install needed) and prints
the diode current against the PWM duty cycle, the pulse timing and the temperature drift; filter_test.cir gives the ripple and
settling of the real 100 kHz PWM through the two RC stages.

    python3 run_sim.py            full table
    python3 run_sim.py 0.7        one duty cycle (0 to 1)

Needs: the KiCad Flatpak (org.kicad.KiCad) and python3 on the host. The current is the emitter-resistor voltage divided by
Re (4.7 ohm). Models are generic (see laser_driver.cir); check against the real parts on the bench.
"""
import bisect, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
RE = 5.0   # two 10 ohm resistors in parallel
NG = '''import ctypes, sys
lib = ctypes.CDLL("/app/lib/libngspice.so.0")
CB = ctypes.CFUNCTYPE
SC = CB(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
CE = CB(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
SD = CB(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
SI = CB(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
BG = CB(ctypes.c_int, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
out = []
sc = SC(lambda s, i, p: (out.append(s.decode(errors="replace")), 0)[1]); ss = SC(lambda s, i, p: 0)
ce = CE(lambda a, b, c, d, e: 0); sd = SD(lambda a, b, c, d: 0); si = SI(lambda a, b, c: 0); bg = BG(lambda a, b, c: 0)
lib.ngSpice_Init(sc, ss, ce, sd, si, bg, None)
for cmd in sys.argv[1:]:
    lib.ngSpice_Command(cmd.encode())
print("\\n".join(out))
'''

def run(vdac, temp=27.0):   # vdac here is the duty cycle (0 to 1)
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        net = open(os.path.join(HERE, "laser_driver.cir")).read().replace("{PWMV}", str(round(3.3 * vdac, 4))).replace("{TEMP}", str(temp))
        open(os.path.join(d, "net.cir"), "w").write(net)
        open(os.path.join(d, "ng.py"), "w").write(NG)
        cmds = ["source " + os.path.join(d, "net.cir"), "run", "wrdata " + os.path.join(d, "out.txt") + " v(em) v(cath) v(plus)"]
        subprocess.run(["flatpak", "run", "--filesystem=" + d, "--command=python3", "org.kicad.KiCad", os.path.join(d, "ng.py")] + cmds,
                       capture_output=True, text=True, check=True)
        rows = []
        for line in open(os.path.join(d, "out.txt")):
            v = [float(x) for x in line.split()]
            rows.append((v[0], v[1] / RE, v[3], v[5]))      # time, current, v(cath), v(plus)
    return rows

def metrics(rows):
    t = [r[0] for r in rows]; i = [r[1] for r in rows]; vc = [r[2] for r in rows]; plus = [r[3] for r in rows]
    ip = i[bisect.bisect_left(t, 5.9e-6)]
    t50 = next(tt for tt, p in zip(t, plus) if p > 1.65 and tt > 0.5e-6)
    t10 = next(tt for tt, x in zip(t, i) if x > 0.1 * ip and tt > 0.5e-6)
    t90 = next(tt for tt, x in zip(t, i) if x > 0.9 * ip and tt > 0.5e-6)
    peak = max(i[bisect.bisect_left(t, 1e-6):bisect.bisect_left(t, 6e-6)])
    return dict(I=ip, delay=t10 - t50, rise=t90 - t10, overshoot=(peak / ip - 1) * 100,
                vcath=min(vc[bisect.bisect_left(t, 2e-6):bisect.bisect_left(t, 6e-6)]))

def filter_test():
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        open(os.path.join(d, "ng.py"), "w").write(NG)
        cmds = ["source " + os.path.join(HERE, "filter_test.cir"), "run", "wrdata " + os.path.join(d, "f.txt") + " v(nb)"]
        subprocess.run(["flatpak", "run", "--filesystem=" + d, "--filesystem=" + HERE, "--command=python3", "org.kicad.KiCad", os.path.join(d, "ng.py")] + cmds,
                       capture_output=True, text=True, check=True)
        rows = [tuple(float(x) for x in l.split()[:2]) for l in open(os.path.join(d, "f.txt"))]
    t = [r[0] for r in rows]; v = [r[1] for r in rows]
    final = sum(x for tt, x in zip(t, v) if tt > 12e-3) / max(1, sum(1 for tt in t if tt > 12e-3))
    out = {"final_V": final}
    for tol in (0.05, 0.01):
        out["settle_%g%%_ms" % (tol * 100)] = 1e3 * [tt for tt, x in zip(t, v) if abs(x - final) > tol * final][-1]
    # ripple at the PWM frequency: the last 2 ms with a 20-cycle moving mean removed
    n = 20000; step = 1e-7
    tu = [12e-3 + k * step for k in range(n)]
    xs = []; j = 0
    for tt in tu:
        while j + 1 < len(t) and t[j + 1] < tt: j += 1
        xs.append(v[j] + (v[min(j + 1, len(v) - 1)] - v[j]) * (tt - t[j]) / ((t[min(j + 1, len(t) - 1)] - t[j]) or 1))
    w = 2000
    mean = [sum(xs[k:k + w]) / w for k in range(0, n - w, 1)]
    res = [xs[k + w // 2] - mean[k] for k in range(len(mean))]
    out["ripple_uV_pkpk"] = (max(res) - min(res)) * 1e6
    return out

if __name__ == "__main__":
    if len(sys.argv) > 1:
        m = metrics(run(float(sys.argv[1]))); print({k: float("%.4g" % v) for k, v in m.items()}); sys.exit()
    print("duty  PWM avg   current   delay   rise    overshoot   cathode V (lowest)")
    for v in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        m = metrics(run(v))
        print("%.1f   %.2f V   %5.1f mA  %3.0f ns  %3.0f ns  %5.1f %%     %.2f" % (v, 3.3 * v, m["I"] * 1e3, m["delay"] * 1e9, m["rise"] * 1e9, m["overshoot"], m["vcath"]))
    print("temperature at duty 0.6:")
    for T in (0, 27, 50):
        print("  %2d C  %.1f mA" % (T, metrics(run(0.6, T))["I"] * 1e3))
    f = filter_test()
    print("100 kHz PWM, duty 0.5 through the filter: settles to 5 %% in %.1f ms and 1 %% in %.1f ms; ripple %.0f uV pk-pk (final %.4f V)" %
          (f["settle_5%_ms"], f["settle_1%_ms"], f["ripple_uV_pkpk"], f["final_V"]))
