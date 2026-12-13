<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Laser driver (5 V, through-hole)

The small board in the laser housing, 100 x 28 mm, revision 0.1.

**Status:** assembled boards passed staged tests with an LED and a photodiode in place of the laser, and the prototype
instrument runs the laser module through one. The files here differ from those boards in that lettering on the copper
layers has been removed; they have not been manufactured in this form. Gerber and drill files:
[`../exports/gerbers/`](../exports/gerbers/).

**Current limit.** With R4 alone the board can pass about 100 mA (PWM at 100 % duty; estimated from the bench results with two resistors). The laser module is rated at 70 mA.
**Only the software keeps the current within the rating**, by limiting the duty to 60 %.

## What it does

A small board in the laser housing, fed over the four-wire J_LASER cable from the camera-housing PCB: +5V_CAM, GND, PLUS and LASER_CTRL.
PLUS (3.3 V logic from the PB2's PRU) gates the laser for the pulse. LASER_CTRL is a PWM from the PB2 (EHRPWM2_A on P1.36, through R10, straight
to J_LASER pin 5) that sets the peak current: the duty cycle is the setting. The pulse width stays fixed. The laser is the LaserTree LT-660030-SM-FC fibre-coupled module (660 nm, 31 mW at its rated 70 mA and 2.3 V, test report of
2026-11-05; pin 1 LD+, pin 2 LD-; the report does not say whether its case is connected to a pin, so it should be mounted on plastic, not carbon-fibre filament, so that the case floats, until that is checked). The unmarked 650 nm diode used on the bench before it had its case tied to its cathode.
The software limits the duty to 60 % (`LASER_MAX_DUTY_PERCENT` in `src/canary/hardware.py`), about 56 mA, below the module's 70 mA rating.
The trigger firmware sets the PLUS width: 0.2 µs by default, and at most 1 µs from the web interface. The current pulse is about 0.7 µs longer than
PLUS (see Bench results).

Circuit (see `simulation/laser_driver.cir`):

- A divider and two RC stages turn the PWM into a steady voltage: R1 10 kΩ in series, R2 22 kΩ to ground (scales 3.3 V to about 2.3 V at full duty, and
  holds the line low when the PWM is off), C1 100 nF, then R8 10 kΩ and C4 100 nF.
- An op-amp follower (LM358, DIP-8) buffers it; 470 Ω from its output feeds the base of Q1.
- Q1 (small-power NPN, 0.8 A class such as a BC337) is the current sink: collector to the laser cathode, emitter through R4 (10 Ω) to ground.
  The current is about (base voltage − Vbe) / 10 Ω, so it cannot exceed that at 100 % duty: about 0.1 A. R9, in parallel with R4 on the schematic and board, is left empty; the simulation and the bench results below have both fitted (5 Ω), which gives twice the current.
- Q4 inverts PLUS (4.7 kΩ base and collector resistors); Q3 pulls Q1's base to ground whenever PLUS is low, so the laser is off by default.
- A Schottky diode across the laser protects it from reverse voltage; 100 µF and 100 nF decouple the 5 V at the board.

## Simulation (ngspice from the KiCad Flatpak)

`python3 simulation/run_sim.py` (needs the KiCad Flatpak and python3). Result, generic models, 150 nH cable inductance per line,
the PWM's average level standing in for the PWM in the current runs and the real 100 kHz PWM in the filter run:

| PWM duty | average | peak current | delay after PLUS | 10–90 % rise | overshoot |
|---|---|---|---|---|---|
| 0.3 | 0.99 V | 2 mA | 326 ns | 354 ns | none |
| 0.4 | 1.32 V | 24 mA | 366 ns | 122 ns | none |
| 0.5 | 1.65 V | 50 mA | 352 ns | 100 ns | none |
| 0.6 | 1.98 V | 76 mA | 344 ns | 90 ns | none |
| 0.7 | 2.31 V | 103 mA | 338 ns | 86 ns | none |
| 0.8 | 2.64 V | 128 mA | 334 ns | 82 ns | none |
| 0.9 | 2.97 V | 153 mA | 330 ns | 80 ns | none |
| 1.0 | 3.30 V | 178 mA | 328 ns | 76 ns | none |

Below about 0.3 duty the current is near zero. Above 0.4 the slope is about 0.26 A per unit of duty: with the PB2's PWM at 100 kHz that is a few mA per 1 % and about
0.25 mA per count at 10 bits of resolution (the resolution is an estimate from the clock, not read from the kernel). At duty 0.6 the current moves from 72 mA at 0 °C to 80 mA at 50 °C
(about ±5 %). With PLUS high for 5.00 µs the current is above half its peak for about 5.3 µs. The lowest cathode voltage is 2.4–3.4 V, so Q1 keeps more than 1.5 V across it.
The real 100 kHz PWM at duty 0.5 settles to 5 % in 6.4 ms and 1 % in 9.4 ms, with 11 µV peak-to-peak of ripple left on the control voltage.

Resistor values: every resistor in the design is in the Pi Hut "Ultimate Resistor Kit" (1/4 W metal film: 10 Ω, 20 Ω, 47 Ω, 100 Ω, 220 Ω, 330 Ω, 470 Ω, 1 kΩ, 2.2 kΩ, 4.7 kΩ, 10 kΩ, 22 kΩ, 47 kΩ,
100 kΩ, 220 kΩ, 470 kΩ, 1 MΩ); The emitter resistance is one or more 10 Ω resistors in parallel because the kit has nothing between 0 Ω and 10 Ω. The capacitors, transistors, op-amp and diode are not in the kit.

## Optional extra emitter resistors (higher peak current)

**Do not fit these with the laser module specified here:** they take the current further beyond its rating.

R9, R14 and R15 (10 Ω) are on the schematic and the board in parallel with R4, and are not populated (the schematic marks only R14 and R15 so). With all four fitted the emitter resistance is
2.5 Ω instead of 10 Ω, so the same control voltage gives about four times the current, for a different laser rated for it. From a 5 V supply about 0.4 to 0.45 A
is the most this circuit can pass (calculated), and the base resistor R3 may need a lower value.

## Optional manual current set (trimmer in place of the PWM)

**This bypasses the software limit:** the trimmer's full travel reaches about 100 mA, above the laser module's 70 mA rating.

R11 (10 kΩ), R12 (2.2 kΩ), RV1 (10 kΩ trimmer, Bourns 3296Y) and R13 (100 kΩ) are drawn on the schematic but are **not on the board**. They are built off the board (a small piece of
stripboard) and wired to the three-pin header J3 (+5 V, NB, GND), with **R8 omitted**:

- R11 and R12 in series (12.2 kΩ) from +5 V to one end of RV1; RV1's other end to GND. That end of RV1 sits at 2.25 V, the same as full PWM duty, so RV1 turns the
  current from 0 to the same cap as the PWM.
- RV1's wiper goes to J3 pin 2 (NB, the op-amp input). R8 is left out so that the PWM filter does not load or fight the wiper; C4 stays and smooths the wiper.
- R13 (100 kΩ from NB to GND) holds NB low if the wiper lifts off the track.
- R1, R2 and C1 may stay fitted or be left out; with R8 omitted they no longer reach the op-amp. The CTRL line can stay connected to the PB2 with the PWM off.
- PLUS gating is unchanged. Start with the wiper at the grounded end and raise it while watching the pulse (a resistor in place of the diode first).
- J3 is do-not-populate by default; the header is soldered in only when the option is used.

## Bench results (breadboard, 2026-10-20)

These and the two sections after them were made before the laser module arrived, with a resistor or an earlier, unmarked 650 nm diode as the load, and with R4 and R9 both fitted (5 Ω).

The circuit was built on a breadboard on the PB2 and driven into a resistor in place of the laser (20 Ω, then 10 Ω from duty 60 % upward), with D2 not fitted. The supply was the 5 V camera boost. The PWM
(100 kHz, P1.36) was set through sysfs; PLUS was a PRU0 laser test firmware (30 µs pulses at 100 Hz). The current is the voltage across R4 and R9 in parallel (5 Ω) divided by 5 Ω;
the voltage across the load resistor gave the same value to within 3 % at the steady-state points.

| PWM duty | LM358 pin 3 (DC) | Peak current (30 µs pulse) | Simulated |
|---|---|---|---|
| 0 % | 0 V | 0 (also with PLUS low at 50 % duty) | 0 |
| 10 % | 240 mV | | |
| 20 % | 504 mV | | |
| 30 % | 728 mV | about 5 mA (PLUS held high) | 2 mA |
| 40 % | | about 34 mA (PLUS held high) | 24 mA |
| 50 % | 1140 mV | 58 mA (20 Ω load); 64 mA with PLUS held high | 50 mA |
| 60 % | | 96 mA | 76 mA |
| 70 % | 1580 mV | 125 mA | 103 mA |
| 80 % | | 150 mA | 128 mA |
| 90 % | | 178 mA | 153 mA |
| 100 % | 2220 mV | 200 mA | 178 mA |

- The gate holds the laser off: with PLUS low and the PWM at 50 %, Q1's base read 0.02 V and no current flowed.
- The measured current is above the simulation because the real BC337's base-emitter voltage is about 0.68 V where the simulation's model gives 0.85 V. The simulated 178 mA cap becomes about 200 mA.
- Steady-state readings with PLUS held high ran about 10 % above the pulsed ones (Q1 warms); the pulsed values are the ones in the table.
- Timing at 50 to 100 % duty: the current starts to rise about 0.66 to 0.68 µs after PLUS rises, and takes about 0.24 µs (50 %) growing to about 0.37 µs (100 %) to reach the top; it starts to fall about 1.36 µs after PLUS falls and takes about 50 ns. So a PLUS pulse gives a current pulse about 0.7 µs longer. The flat top is clean at every setting measured. The simulation gave 330 ns delay and a rise of 76 to 354 ns.
- Ripple at the top of the pulse (10 mV, 5 µs period) and at LM358 pin 3 (about 12 mV at 0 % duty) equals what the scope shows with its probe tip on ground, so it is measurement pickup, not the circuit.
- With a 20 Ω load the cap would not be reached (about 5 V in total would be used at 200 mA), so the 10 Ω load was used above 50 % duty. The earlier 650 nm bench diode dropped about 2.7 V at 0.2 A, like about 13 Ω.
- The 3.3 V PWM level was 3.32 V peak to peak at 100.2 kHz (3.38 V maximum) at CTRL. The PWM from P1.36 gave an average at pin 3 within 2 % of the filter's calculation from 50 % duty up; below 50 % the readings were up to 49 mV above it.

## Bench results with the laser diode (2026-10-20)

The same breadboard circuit drove the earlier 650 nm fibre-coupled bench laser (D2 fitted, red lead to the 5 V rail, cathode to Q1's collector), with PLUS from the PRU0 laser test firmware (30 µs pulses at 100 Hz, so
a duty cycle of 0.3 %) and the PWM stepped up from 30 % duty. A photo-resistor (light-dependent resistor) in front of the fibre end gave a relative light reading; it responds over seconds, and
its response is not linear in light, so the values show the trend, not a calibrated power. The 40 % and 50 % values were still falling when noted.

| PWM duty | Peak current (Ve across R4 and R9, ÷ 5 Ω) | Photo-resistor | Conductance (1 ÷ resistance) |
|---|---|---|---|
| 0 %, 30 % | 0, 5 mA | over its range (same as dark) | |
| 40 % | 30 mA | 25.3 MΩ, still falling | 0.040 µS |
| 50 % | 57 mA | 12.1 MΩ, still falling | 0.083 µS |
| 60 % | 90 mA | 7.55 MΩ | 0.132 µS |
| 70 % | 117 mA | 5.55 MΩ | 0.180 µS |
| 80 % | 146 mA | 4.40 MΩ | 0.227 µS |
| 90 % | 173 mA | 3.62 MΩ | 0.276 µS |
| 100 % | 198 mA | 3.20 MΩ | 0.313 µS |

- The peak current with the laser matches the resistor-load values to within about 6 % (the table above in Bench results), so the driver behaves the same with the diode.
- The light reading rises at every step up to 100 %, with no knee or droop; the last step rises a little less than the earlier ones. Extending the straight part of the curve back suggests the light starts near 6 mA, which
  is only a rough figure.
- A faint red glow was visible at 100 % (about 200 mA, 0.3 % duty). No light was visible at 30 or 50 mA, where the average light is lower.
- The peak current of about 200 mA at 100 % duty was accepted for that diode: it had run continuously at that current from a bench supply, where it got warm. This does not apply to the laser module.

## Bench results with the camera as the detector (2026-10-20)

The camera sensor (OV9281, 3 µm pixels, the bare fibre about 15 mm away, in a light-tight box) was used as a relative light detector with
`src/canary/tools/laser_sweeps.py`: a 5 ms exposure, the laser pulse 3 ms after the camera trigger (inside the exposure window), gain 0 unless stated, spot patch of
21 × 21 pixels at the centre of the laser spot minus a background patch away from it. The sensor compresses levels above about 150.

| Pulse width (full current, about 200 mA) | Signal | Per µs |
|---|---|---|
| 3 µs | +6.0 | 2.0 |
| 5 µs | +11.4 | 2.3 |
| 10 µs | +25.9 | 2.6 |
| 20 µs | +51.1 | 2.6 |
| 50 µs | +101 | 2.0 |
| 100 µs | +153 | 1.5 |

| Duty at a 100 µs pulse | 30 % | 40 % | 50 % | 60 % | 70 % | 80 % | 90 % | 100 % |
|---|---|---|---|---|---|---|---|---|
| Signal | −3.4 | +19.9 | +56.2 | +84.9 | +106 | +125 | +142 | +153 |

| Camera gain (3 µs, full current) | 0 | 25 | 50 | 75 | 100 |
|---|---|---|---|---|---|
| Black level | 46.8 | 68.4 | 90.2 | 112.8 | 135.4 |
| Signal | +5.8 | +8.6 | +11.2 | +12.9 | +15.6 |
| Noise per pixel | 0.12 | 0.17 | 0.36 | 0.42 | 0.54 |

- Up to 20 µs the signal is proportional to the pulse width (about 2.5 levels per µs), so the optical pulse follows the current pulse; the fall-off at 50 and 100 µs is the sensor's compression.
- The light against current is zero near 15 mA by a straight line through the 30 and 57 mA points, a low threshold, and then bends over (partly sensor compression). The laser's frame-to-frame spread is about 0.5 % at 50 to 100 µs.
- Gain raises the black level and the noise about as fast as the signal (the signal to noise falls from 48 to 29 between gain 0 and 100), so it is of little use; gain 0 is the default.
- At 3 µs the spot centre is only about 6 levels above the background, too little for fringes of a few per cent of the beam to span a whole count, and a 9 mm collimated beam would spread the same light over about 60 times the area. Longer pulses give more (20 µs about +51).

## Not yet known

- The laser module's pulsed current rating: its test report gives none.
- Whether the module's case is connected to one of its pins.
- The simulation uses generic transistor and op-amp models and a diode fitted to the earlier bench diode, so the module's behaviour will differ.

## Looking at the simulation in KiCad

1. Open `canary-laser-driver.kicad_pro` in KiCad 10, then open the schematic.
2. Inspect, then Simulator. The analysis (`.tran 2n 9u 0 2n`, a text item on the sheet) is picked up; press Run.
3. Add signals: use the probe tool on the sheet, clicking the emitter resistor R4 for the laser current (current probe), or a wire such as `/CATH` or `/PLUS` for a voltage.
   Without a current probe, plot `v(/em)` and divide by 5 Ω.
4. Change the current setting by editing the value of V3 (the PWM's average, duty × 3.3 V: 0.99 V to 3.3 V) and running again.
5. V1 to V3, the simulation-only R10 (100 Ω) and the laser model D1 are marked not on the board; J2 (the real diode connector) is excluded from simulation.

This schematic has no cable inductance and an ideal source, and the op-amp model's feedback is taken at the pin, so it gives slightly different currents than `simulation/run_sim.py` (81 mA against 76 mA at a PWM average of 1.98 V, duty 0.6).
ERC reports only warnings: the ground symbol "0" and the label GND on one net (intended, the simulator needs node 0) and the flattened LM358 symbol not matching the library copy.

## Board

`canary-laser-driver.kicad_pcb`: 100 × 28 mm, lying along the tube axis near the wall and held by its short ends, with a 2 mm keep-out strip at each end (no parts, tracks or
copper) for the mounts to grip. The cable connector J1 and the laser connector J2 are at the cable-bulkhead end of the board (J2 just further in); the window end is the opposite end.
The board sits in the printed laser frame (`hardware/mechanical/parts/housing-mounts/laser_cage.py`).
Placement rule used: in the window-end 20 mm of the board, only low parts (about 3 mm or less: the flat resistors and D2) in the central ±6 mm strip; the tall parts (U1,
transistors, C1 to C4 and J1 to J3) elsewhere, and any in that end only at the long edges. All 24 parts are placed with the resistors flat and the 100 µF capacitor lying on its side
(`canary:CP_Radial_D5.0mm_P2.00mm_Lying`, leads bent down at the two pads). The placement was found by an automatic packer (no courtyard overlaps; wire length minimised) and the board was then routed by hand (+5V, ground, EM and CATH at 0.8 mm, the rest 0.25 mm; DRC reports no violations). The silkscreen carries the reference designators and the same name, revision and licence block as the camera board
(`canary:Brand_CANARY_laser-driver`: CANARY, "laser driver v" and the title-block revision, CERN-OHL-S-2.0); the CANARY name is a registered trademark, so derivative boards should delete or replace it (see `docs/branding`).
The ground net is named `0` in the netlist because the simulation's ground symbol is named `0`. The ground pour covers both copper layers.

Test points TP1 to TP7 (1.5 mm pads, `TestPoint_Pad_D1.5mm`, the value is the name for the silkscreen) are on the schematic: +5V, GND, PLUS, NB (the current-set voltage at the op-amp input; a 10 kΩ node, probe with ×10 and a short ground), EM (the emitter node: the laser current is the voltage between EM and ground divided by the emitter resistance, 10 Ω with R4 alone), CATH (Q1's collector and the laser's cathode) and a second GND beside EM for a scope ground spring. The two GND test points (TP2 and TP7) are edge-clip pads for a crocodile clip (`canary:TestPoint_Clip_Edge_5x3mm`): a 5 × 3 mm rectangular pad on each face, joined by three vias, to sit on a long board edge, one near EM and one near U1.
