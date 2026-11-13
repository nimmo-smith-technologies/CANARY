<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Camera-housing PCB: netlist and BOM draft

Status: draft of 2026-10-08, input to the KiCad schematic (#17) and layout (#18). It consolidates the
requirements refresh on #16 (2026-10-07), the decisions made since, and data from vendor documents. Items
marked **TBD** are open; items marked **unverified** have not been checked against a vendor document or on the
bench. Design tool: KiCad 10.

## 1. PocketBeagle 2 interface

The PocketBeagle 2 (PB2) carries female P1 and P2 headers on the face that holds the microSD card (the face
without the user LEDs). The PCB therefore carries two 2 x 18 male pin headers at 2.54 mm pitch, the PB2 plugs
onto them face-down, and the LEDs face away from the PCB.

Geometry from the PB2 RevA design files (board outline 55.05 x 35.05 mm; origin at the lower-left corner of the
outline as seen from the microSD face; the files are CC-BY-SA-4.0, openbeagle.org/pocketbeagle/pocketbeagle-2):

| Item | Value |
|---|---|
| Pin columns | 18, pitch 2.54 mm, x = 49.115 mm (pins 1, 2) down to 5.935 mm (pins 35, 36) |
| P1 rows | y = 3.555 mm (odd pins) and 6.095 mm (even pins) |
| P2 rows | y = 28.955 mm (odd pins) and 31.495 mm (even pins) |
| P1 to P2 | 25.4 mm |
| Through-hole pads | pins 1, 2, 35, 36 of each header: pad 1.52 mm, drill 0.89 mm |

Pins 3 to 34 are surface-mount pads on the board file (1.90 x 1.02 mm, two rows 5.83 mm apart); the socket contacts
lie on the 2.54 mm grid defined by the through-hole pins (confirmed against the PB2, 2026-10-08). Because the PB2 is mounted face-down, its pin pattern appears mirrored when seen from the PCB's top
face. Decision of 2026-10-08: the PB2 is flipped about its long axis, so its x direction is unchanged and the J4 debug
connector (left end of the PB2 drawing, microSD face) is at the bulkhead end of the PCB; the USB-C port (right end,
LED face) and the WiFi dongle are at the far end. In the PCB frame (x along the tube axis, origin at the PB2 outline's
lower-left corner, y up as seen from above) the header rows are: P1 odd pins y = 31.495 mm, P1 even pins y = 28.955 mm,
P2 odd pins y = 6.095 mm, P2 even pins y = 3.555 mm; x as in the table (pins 1, 2 at 49.115 mm).

## 2. Header pin assignments

Net names are those of the PB2 RevA board file where it names a net; other pins appear there by SoC ball.
All six GND pins (P1.15, P1.16, P1.17, P1.22, P2.15, P2.21) connect to ground. Every pin not listed is unconnected.

| Pin | PB2 net or ball | Project signal | Goes to |
|---|---|---|---|
| P1.07 | USB_5V | Wireless receiver output; charger input | Receiver connector |
| P1.09 | USB1_DM | Camera D− | Camera connector |
| P1.11 | USB1_DP | Camera D+ | Camera connector |
| P1.19 | ball AD22 | Battery sense (AIN0, #25) | Divider midpoint |
| P1.26 | ball D6 | I2C SDA (bench-verified, #13/#30) | RTC module, both sensor connectors |
| P1.28 | ball B3 | I2C SCL (bench-verified, #13/#30) | RTC module, both sensor connectors |
| P1.36 | ball B17 (EHRPWM2_A) | Laser current-set PWM (LASER_PWM) | R10 (100 Ω), then J_LASER pin 5 (net LASER_CTRL). The header pin joins two SoC pads (B17 and V20); only B17 is used. |
| P2.02 | ball U22 | Laser driver PLUS (PRU0 GPO8) | Laser connector, via pull-down |
| P2.04 | ball V24 | Camera FSIN (PRU0 GPO9), TRIG+ | Camera connector |
| P2.06 | ball W25 | 5 V boost SHDN | U1V11F5, with 4.7 kΩ pull-down |
| P2.08 | ball W24 | Unused (was the 9 V boost enable; the 9 V boost was removed on 2026-10-17) | No-connect |
| P2.10 | ball AD21 (GPIO0_91) | Unused (was the laser driver EN; removed 2026-10-18 with jumper J7 and the EN pull-down R7) | No-connect |
| P2.12 | PWR_BTN | Power button / wake | Reed switch to GND |
| P2.14 | VBAT | Battery positive | Battery pad, boost inputs |
| P2.16 | BAT_TS | Charger temperature-sense pin | 10 kΩ to GND (no NTC) |
| P2.23 | VDD_3V3 | 3.3 V for RTC and sensors only | RTC module, sensor connectors |
| P2.35 | AIN5 (as named in the PB2 symbol) | Dock sense, USB_5V through a divider (decision of 2026-10-16) | Divider midpoint, from the USB_5V net (P1.07 and the receiver connector) |

Deliberately unconnected: P1.01 VIN_5V (the board is powered from the battery), P1.05 USB1_VBUS (sense-only, #14),
P1.24 and P2.13 VSYS (board output). P2.26 NRESET is a candidate for breakout (section 7).

## 3. Connectors

All wire connectors are JST PH (2.0 mm), vertical through-hole headers, with a different pin count per function so
a plug cannot be fitted to the wrong socket; each is labelled on the silkscreen with its function and pin 1.
Exact manufacturer part numbers are **TBD**.

| Ref (draft) | Function | PH pins | Signals |
|---|---|---|---|
| J_RX | Wireless receiver | 2 | USB_5V, GND (2-pin PH from the connector kit in hand) |
| J_BAR, J_CEL | Bar30, Celsius (identical, same I2C bus) | 4 | VDD_3V3, SCL, SDA, GND |
| J_CAM | Camera | 5 | +5V_CAM, GND, USB1_DP, USB1_DM, TRIG+ |
| J_LASER | Laser housing | 6 (four populated, two blank cavities) | +5V_CAM (pin 2, from the 5 V boost), GND (shared return), PLUS, LASER_CTRL (pin 5: the current-set PWM from P1.36 through R10) |
| Battery pads | Battery pigtail | solder pads | BAT+, BAT− |

- The Blue Robotics sensor cables are re-terminated with PH plugs.
- J_LASER is fed by the Blue Robotics Ping cable (BR-100452: four conductors, 24 AWG). The 5 V supply return and the PLUS return share one wire.
- The battery connects through a PH two-pin pigtail soldered to through-hole pads, so the connector on the cell
  side can be re-pinned for locally sourced batteries. The pads are sized for the 22 AWG pigtail wire, with a cable-tie slot
  or hole for strain relief.
- **No reverse-polarity protection** on the battery input (decision of 2026-10-08). The user documentation must state
  this prominently (section 6). The battery pads are labelled on the underside silkscreen: BAT+ (pad 1, the square pad) and BAT-, with the words NO REVERSE PROTECTION between them (2026-10-19).
- F1, resettable fuse (PPTC) Bourns MF-RHT200/32 in series with BAT+ (between the battery pads and the VBAT node). Datasheet values at 23 °C: hold 2.0 A, trip 3.8 A, 32 V, 50 A maximum fault current, 0.045–0.110 Ω, maximum trip time 3.0 s at 12.5 A; hold current falls with temperature (the datasheet's MF-RHT200/32 derating row is internally inconsistent at the cold end; the MF-RHT200 row gives 1.46 A at 60 °C and 1.11 A at 85 °C). Radial disk, lead pitch 5.1 mm, 0.51 mm leads, body up to 9.4 x 14.0 x 3.0 mm, so it is mounted lying flat on the underside where the removed 9 V boost was, next to the RTC module. The footprint's two holes take a bare wire link in place of the fuse. The cell datasheet gives no overcurrent protection figures (the cell is described only as "with PCM"). The fuse does not protect against seawater ingress.
- Reed switch (P2.12 to GND): on the board, on a long edge (section 4); see placement constraints below.

## 4. Modules and parts

| Part | Use | Notes |
|---|---|---|
| Pololu U1V11F5 5 V boost | Camera supply | Pins VIN, GND, SHDN, VOUT: four ø1.02 mm holes at 2.54 mm pitch, 1.27 mm from the lower board edge, the first 1.91 mm from the side edge; board 11.4 x 15.2 mm, 1.02 mm thick, components up to 1.8 mm high (Pololu dimension drawing, reg12a). Input 0.5–5.5 V, 1.2 A input-current limit; SHDN pulled up to VIN by 100 kΩ on the module, disabled below 0.4 V when VIN is above 1.5 V; shutdown current under 100 µA typical; no pass-through when disabled; **no reverse-voltage protection** (The Pi Hut product page). Pin order along the edge (read from the module): SHDN, VIN, GND, VOUT. Mounted on the underside with its components toward the PCB (module turned over), so pad 1 is the hole at the far end of the row from where it would be with the components away. Input from VBAT |
| *(removed 2026-10-17)* Pololu U3V40F9 9 V boost | Was the laser driver supply | Removed with R2, C4, C5 and the +9V_LASER test point: the laser is driven from the 5 V rail by a simple 5 V current-sink driver (see the laser decision below). The PB2 pin P2.08 that enabled it is unused. |
| *(no part)* Laser current-set PWM | Laser current-set voltage | The PCF8591 originally planned for this is no longer manufactured, so there is no DAC chip. The PB2's EHRPWM2_A on header pin P1.36 (ball B17; enabled in the PB2 device tree, `pwmchip1`) makes a 100 kHz PWM; R10 (100 Ω) goes straight to J_LASER pin 5, and the laser board filters it (two RC stages) into the current-set voltage. The 30 kΩ shunt on the laser board holds the line low when the PWM is off. Duty resolution is about 10 bits (about 0.3 mA per step). |
| DFRobot DFR0819 RTC module (DS3231) | RTC | 22.5 x 21 mm, seven pins VCC, GND, SCL, SDA, INT, RST, 32K; 10 kΩ pull-ups to VCC on SCL, SDA, INT and 32kHz, 100 nF on VCC and VBAT, two mounting holes (DFR0819 schematic V1.0). DS3231 datasheet: temperature in registers 11h and 12h at 0.25 °C resolution, ±3 °C accuracy, updated every 64 s. Measured on the module (2026-10-08): pin pitch 2.54 mm, pin row 1.5 mm from its long edge, VCC and the first mounting hole both 3.0 mm from the end edge; two mounting holes 2.5 mm diameter, 15 mm apart, centred 2.2 mm from the edge opposite the pins; the module lies flat on its header with its back (the battery holder) facing away from the PCB so the cell can be replaced; overall height 8.5 mm. DFRobot's DFR0819 dimension drawing is not published. Footprint `DFRobot_DFR0819_RTC_1x07_P2.54mm`. The module's pull-ups are the only I2C pull-ups |
| Littelfuse MDCG-4-17-23 reed switch | Wake and shutdown (P2.12 to GND) | Axial glass switch, body 15.24 mm max x 2.28 mm max dia, 0.5 mm leads, 17–23 ampere-turn pull-in range (part-number suffix; datasheet LFSI-S-A0001309905-1 covers the MDCG-4 family); contact resistance 0.1 Ω max, carry 1.2 A, switching 0.5 A. Leads bent to a 20.32 mm hole spacing (the spacing already used on the bench). On a long edge of the board in the margin beside the PB2, body parallel to the edge. The magnet distance and orientation needed through the wall are **TBD** (bench test, #25) |
| Passives | See below | |

Passives:
- SHDN pull-down 4.7 kΩ to GND (P2.06).
- (Removed 2026-10-17: the 9 V boost enable pull-down R2.)
- Laser PLUS pull-down: value **TBD** from bench measurement (open-circuit level, input current at 3.3 V, turn-on threshold).
- BAT_TS: 10 kΩ to GND.
- Battery sense: 100 kΩ / 100 kΩ divider (R4, R5) from VBAT to P1.19, plus a filter capacitor (C1, value **TBD**).
- Dock sense (decision of 2026-10-16; R8 and R9 100 kΩ, filter capacitor C2): a 100 kΩ / 100 kΩ divider from the USB_5V net (the receiver output at P1.07) to P2.35 (AIN5), plus a filter capacitor (value **TBD**, as for the battery sense). No firmware-readable signal tells whether the board is docked otherwise: the netlist has no charger status line, and the battery voltage alone cannot show it (on the 2026-10-09 dock run, 3663 mV at +0.03 A net and 3576 mV at -0.13 A net, about 0.5 Ω, against the cell's spread with state of charge). The ADC's scale in the board's driver is 0.8057 mV per count (3.3 V full scale for 4096 counts), and the battery divider's midpoint already reaches 2.1 V at 4.2 V, so the same divider was expected to be within range: 5.04 V (the receiver's high state) about 2.5 V, 4.4 V (the low state on a running board) about 2.2 V, and an absent receiver 0 V. Measured on the first camera PCB (2026-10-24): with USB_5V at 4.33 V (low state, board running) the pin reads 0.94 V (1100 to 1160 counts), not 2.2 V; with the receiver absent it reads 0 V (6 counts). R8 and R9 each measure 100 kΩ with the PB2 removed, so the PB2 loads the pin by about 39 kΩ to ground (calculated; AIN5 is the PA20 pin of the PB2's ADC microcontroller, which is also its SWCLK pin; an internal pull-down there is not verified). Firmware (issue #24) is therefore to treat a reading above about 0.4 V at the pin (about 500 counts) as docked; the reading in the receiver's high state is not yet measured. A later board revision should use AIN1, AIN2 or AIN3 (P1.21, P1.23, P1.25) instead. The 200 kΩ load is about 25 µA at 5 V and only while the receiver is powered. P2.36 (AIN7) stays free.
- Bulk capacitance at the 5 V boost input (C3): 100 µF 16 V aluminium electrolytic, radial, 5 mm diameter and 2.0 mm pitch (footprint `CP_Radial_D5.0mm_P2.00mm`; the kit's "5x11" is taken as diameter x length, to be confirmed on the part). Pololu recommends at least 33 µF close to the module input. C1 and C2 (the sense-divider filters) are 100 nF ceramic, 3 mm lead pitch (footprint `canary:C_Ceramic_P3.00mm`, measured on the kit's parts). C4 and C5 (9 V side) were removed. The DAC part and C6 were dropped on 2026-10-17 (PCF8591 no longer manufactured).
- Test points (pads, 1.5 mm, on the underside in a block near the middle of the board, each labelled on the silkscreen with its full net name, not its reference): GND (TP1), VBAT (TP2), +5V_CAM (TP3), LASER_CTRL (J_LASER pin 5, TP4), VDD_3V3 (TP5) and LASER_PLUS (TP7). The GND test point is an edge-clip pad for a crocodile clip (`canary:TestPoint_Clip_Edge_5x3mm`, a 5 × 3 mm pad on each face joined by vias, on a long board edge). Moved from the top face on 2026-10-19; the clip pad added 2026-10-21. The PWR_BTN test point (TP6) was removed on 2026-10-21; P2.12 is reachable at the reed switch.
- Off-state current contributions from vendor figures (not measured): PMIC about 15–22 µA; U1V11F5 under 100 µA
  typical with SHDN low, plus about 40 µA through its pull-up and the 4.7 kΩ pull-down at 4.2 V. With the laser driver
  fed from the 5 V boost (which has no pass-through when disabled), the driver's 6–10 mA idle drain (measured on the bench,
  not reduced by grounding EN) flows only while the camera supply is on.
- The 5 V boost output must not connect to USB_5V.
  The laser driver's own +5V pin (if a driver with one is used) is an output and stays unconnected.

## 5. Mechanical constraints

| Item | Value | Source |
|---|---|---|
| Tube internal diameter | 49.5 ± 1.5 mm; design to 48.0 mm | Blue Robotics WTE locking tube page |
| Battery PKCELL LP803860 | 62 x 38.5 x 8.5 mm maximum, 100 mm UL1007 24 AWG leads | Cell datasheet, page 5 |
| PB2 | 55.05 x 35.05 mm outline, 1.6 mm PCB; maximum height 13.6 (units not stated) | PB2 RevA files; docs.beagleboard.io |
| Bulkhead (WTE2 flange cap, BR-100276-004; STEP BR-102922-004_RevB) | One solid 63.5 x 58.0 x 21.7 mm, tube axis along Z. Four M10 penetrator holes at (±14.1, 0) and (0, ±14.1) mm; four 2.5 mm holes at (±15.2, ±15.2) mm (square 30.4 mm); eight 2.0 mm holes at about 21.7 mm radius | Blue Robotics STEP, read with FreeCAD |
| PCB mounting | A 3D-printed holder (to be designed) fixes the PCB to the four 2.5 mm holes; the PCB lies along the tube axis | Decision of 2026-10-08 |
| Wire connectors | Vertical PH headers need headroom for the wire bend; place along the tube axis, away from the PB2 stack | |
| Connector ends | Bulkhead end: J_BAR, J_CEL, J_LASER (next to the penetrators), J4 debug cable access with clearance. Far end: J_CAM, the USB-C port and dongle | Decision of 2026-10-08 |

Other placement constraints: the four user LEDs stay visible through the acrylic wall; the reed switch and magnet
positions need testing through the wall (#25); the receiver coil position (#26) fixes where the receiver connector
lands; clearance for the OTG shim and WiFi dongle at the PB2's USB-C port; fit within the camera housing (#18). The
stack fit (PCB, headers, PB2, battery) has not been computed yet; the battery alone clears the 48.0 mm bore with about
4 mm radial margin.

## 6. Requirements for the user documentation

- The battery input has no reverse-polarity protection. The pigtail's polarity must be checked against the cell before
  connecting; JST-style connectors and cells do not share a standard pin polarity. A reversed battery will damage the
  boost regulators (the U1V11F5 is stated to have no reverse-voltage protection)
  and possibly the PB2.
- Use protected cells only (with a protection circuit). The low-battery cutoff is software; a cell without
  protection can be over-discharged if the software fails.
- Cell limits from the datasheet: charge 0–45 °C, discharge −20 to 60 °C, 4.2 V charge limit, 3.0 V end of discharge,
  1C maximum continuous discharge, not left on charge for more than 24 h.

## 7. Requirements from the 2026-10-07/08 discharge run

Accepted (2026-10-08):

- Bulk capacitance close to both boost inputs, for their start-up surge (parts to be ordered; section 4).
- Wide copper on VBAT: the `Power_VBAT` net class (1.5 mm tracks) covers it; the battery return is the GND pours.
- Test points on VBAT, +5V_CAM, LASER_CTRL, VDD_3V3, GND (an edge-clip pad) and LASER_PLUS (section 4).
- A resettable fuse in series with BAT+ (section 3), with a wire link as the option to omit it.

Not adopted (2026-10-08):

- A way to power-cycle the PMIC from outside the sealed housing and a hardware undervoltage cutoff independent of Linux.
  If the system becomes unresponsive, the housing is opened and the battery disconnected; the user documentation
  states this.

Still a placement consideration:

- RTC module placement away from the SoC and the boost converters if its temperature is to represent the housing.

## 8. Open items

- Laser (decision of 2026-10-17, for the unmarked bench diode): the diode is 650 nm, with its case tied to its cathode (grounded-cathode arrangement) and a forward voltage of about 1.9 V at 20 mA, 2.1 V at 50 mA, 2.3 V at 0.1 A and 2.7 V at 0.2 A (bench supply in current-limit mode); its rated current is unknown (unmarked). Output on an LDR flattened above about 0.1 A. A 5 V current-sink driver on a separate small board in the laser housing replaces the 8–28 V driver and the 9 V boost; the peak current is set by a PWM duty cycle on J_LASER pin 5 (filtered on the laser board) and the pulse by PLUS (the pulse width stays fixed). Bench measurements still needed: the diode's power against current (camera or power meter), the driver's pulse rise time against a resistor and then the diode, and the PLUS threshold. **Update 2026-11-13:** the module fitted is the LaserTree LT-660030-SM-FC: 660 nm, 31 mW at its rated 70 mA and 2.3 V, FC/APC, pin 1 LD+ and pin 2 LD- (test report of 2026-11-05); the report gives no maximum or pulsed current and does not say whether the case is connected to a pin.
- Dock sense: with no receiver connected and the PB2 running on the battery the pin reads 0 V (6 counts, first camera PCB, 2026-10-24), so the board does not back-feed USB_5V in that case. The maximum voltage the ADC pin tolerates is not checked against a vendor document (the 3.3 V full scale is the driver's reported scale); with this divider at most about 1.1 V is expected at the pin.
- Choices: the J_LASER and other JST part numbers, and #26. Values set from the Pi Hut resistor, ceramic and electrolytic kits (2026-10-18): R6 10 kΩ, C1 and C2 100 nF, C3 100 µF 16 V. J7 (the PWM/EN jumper) and R7 (the EN pull-down) were dropped on 2026-10-18. Still to check: the PWM output on P1.36 with a scope, and the PWM permissions after a reboot (the canary user could export and drive the channel on 2026-10-17 without root).
  capacitor value, the bulk capacitor parts and footprints, the J_LASER and other JST part numbers, and #26.
- Mechanical checks: PH header height, wire-bend space under the PH connectors against the battery, dongle clearance over
  C1, the underside clearance of the flat-mounted fuse against the PB2 header pin tails.
