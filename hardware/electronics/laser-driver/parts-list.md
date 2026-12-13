<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Laser driver board: parts list

From the schematic (`kicad-cli sch export bom`), with type and rating notes added. Every resistor is in the Pi Hut
Ultimate Resistor Kit (1/4 W metal film); the 100 nF ceramic and 100 µF 16 V electrolytic capacitors are in the Pi Hut
ceramic pack and 200-piece electrolytic kit. Suppliers and the camera-housing board's parts are in the
[bill of materials](../../../docs/bom.md).

| Ref | Qty | Value / type | Package | Notes |
|---|---|---|---|---|
| Q1 | 1 | BC337 NPN, 45 V, 0.8 A (gain bin -25 or -40 preferred), **straight leads** | TO-92 in-line (`TO-92_Inline`, leads 1.27 mm apart in a row) | The current sink. Simulated with a gain of about 250. |
| Q3, Q4 | 2 | onsemi BC547BTA NPN (B gain bin), **formed leads** (ammo pack) | TO-92 in-line wide (`TO-92_Inline_Wide`: leads 2.54 mm apart in a row, 5.08 mm across the outer two). Q1's footprint has the leads 1.27 mm apart, so the two types do not fit each other's places without splaying or squeezing the legs. |
| U1 | 1 | LM358 (N or P suffix) dual op-amp | DIP-8 | Follower. Unused second amplifier is wired. A DIP-8 socket is optional. |
| D2 | 1 | 1N5819 Schottky, 40 V, 1 A | DO-41 | Reverse protection across the laser. |
| R4 | 1 | 10 Ω, 0.25 W | axial, 10.16 mm pitch | Emitter resistance; sets the current scale. **Leave R9 empty:** the schematic and board show it in parallel with R4, but fitting it doubles the current, taking the 60 % duty limit above the laser module's rating. |
| R1, R8 | 2 | 10 kΩ, 0.25 W, 1 % | axial | PWM filter series resistors, stages 1 and 2. |
| R2 | 1 | 22 kΩ, 0.25 W | axial | Divider shunt; holds the line low when the PWM is off. |
| R9, R14, R15 | 0 | 10 Ω, 0.25 W | axial, flat, like R4 | Extra emitter resistors in parallel with R4 (do not populate; not to be fitted with the specified laser module). Each one fitted lowers the emitter resistance for a higher peak current (see README). |
| R3 | 1 | 470 Ω, 0.25 W, 1 % | axial | Base resistor. |
| R5, R6 | 2 | 4.7 kΩ, 0.25 W, 1 % | axial | Inverter. |
| R7 | 1 | 1 kΩ, 0.25 W, 1 % | axial | Q3 base. |
| C1, C3, C4 | 3 | 100 nF ceramic (marked 104), 63 V or less | radial, 3 mm lead pitch (`canary:C_Ceramic_P3.00mm`) | PWM filter (C1, C4) and decoupling (C3). |
| C2 | 1 | 100 µF, 16 V, aluminium electrolytic | radial, 5 mm diameter (5x11 in the kit), 2.0 mm pitch, lying on its side (`canary:CP_Radial_D5.0mm_P2.00mm_Lying`) | Bulk. Mind the polarity (pad 1, square, is +). |
| J3 | 1 | 3-pin header, 2.54 mm, vertical (do not populate unless the manual current set is used) | 2.54 mm | +5 V, NB, GND for an off-board trimmer network (R11 10 kΩ, R12 2.2 kΩ, R13 100 kΩ, RV1 10 kΩ Bourns 3296Y trimmer; see README). |
| J1 | 1 | JST PH header, 4 pins, vertical, through-hole (B4B-PH-K) | 2.00 mm | Cable. Needs mating housing and crimps. |
| J2 | 1 | JST PH header, 2 pins, vertical, through-hole (B2B-PH-K) | 2.00 mm | Laser module. |
| TP1 to TP7 | 7 | Test pads (no part): +5V, GND, PLUS, NB, EM, CATH, GND | 1.5 mm round pads (`TestPoint:TestPoint_Pad_D1.5mm`); the two GND ones (TP2, TP7) are 5 x 3 mm edge-clip pads on both faces (`canary:TestPoint_Clip_Edge_5x3mm`) | See the README. |

Mating parts: PH housings for 4 and 2 ways (PHR-4, PHR-2) and PH crimp contacts (SPH-002T-P0.5S), or pre-crimped PH leads.
