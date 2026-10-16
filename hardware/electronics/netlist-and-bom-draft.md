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
| P2.02 | ball U22 | Laser driver PLUS (PRU0 GPO8) | Laser connector, via pull-down |
| P2.04 | ball V24 | Camera FSIN (PRU0 GPO9), TRIG+ | Camera connector |
| P2.06 | ball W25 | 5 V boost SHDN | U1V11F5, with 4.7 kΩ pull-down |
| P2.08 | ball W24 | 9 V boost enable | U3V40F9, with pull-down under about 3 kΩ |
| P2.10 | ball AD21 (GPIO0_91) | Laser driver EN (LASER_DRV_EN) | J_LASER pin 5, with a pull-down to GND (value **TBD** until the driver's EN polarity, threshold and pull are measured) |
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
| J_LASER | Laser housing | 6 (four populated, two blank cavities) | +9V, GND (shared return), PLUS, EN (pin 5, from P2.10) |
| Battery pads | Battery pigtail | solder pads | BAT+, BAT− |

- The Blue Robotics sensor cables are re-terminated with PH plugs.
- J_LASER is fed by the Blue Robotics Ping cable (BR-100452: four conductors, 24 AWG). The 9 V return and the PLUS return share one wire.
- The battery connects through a PH two-pin pigtail soldered to through-hole pads, so the connector on the cell
  side can be re-pinned for locally sourced batteries. The pads are sized for the 22 AWG pigtail wire, with a cable-tie slot
  or hole for strain relief.
- **No reverse-polarity protection** on the battery input (decision of 2026-10-08). The user documentation must state
  this prominently (section 6).
- F1, resettable fuse (PPTC) Bourns MF-RHT200/32 in series with BAT+ (between the battery pads and the VBAT node). Datasheet values at 23 °C: hold 2.0 A, trip 3.8 A, 32 V, 50 A maximum fault current, 0.045–0.110 Ω, maximum trip time 3.0 s at 12.5 A; hold current falls with temperature (the datasheet's MF-RHT200/32 derating row is internally inconsistent at the cold end; the MF-RHT200 row gives 1.46 A at 60 °C and 1.11 A at 85 °C). Radial disk, lead pitch 5.1 mm, 0.51 mm leads, body up to 9.4 x 14.0 x 3.0 mm, so it is mounted lying flat on the underside between the 9 V boost and the RTC module. The footprint's two holes take a bare wire link in place of the fuse. The cell datasheet gives no overcurrent protection figures (the cell is described only as "with PCM"). The fuse does not protect against seawater ingress.
- Reed switch (P2.12 to GND): on the board, on a long edge (section 4); see placement constraints below.

## 4. Modules and parts

| Part | Use | Notes |
|---|---|---|
| Pololu U1V11F5 5 V boost | Camera supply | Pins VIN, GND, SHDN, VOUT: four ø1.02 mm holes at 2.54 mm pitch, 1.27 mm from the lower board edge, the first 1.91 mm from the side edge; board 11.4 x 15.2 mm, 1.02 mm thick, components up to 1.8 mm high (Pololu dimension drawing, reg12a). Input 0.5–5.5 V, 1.2 A input-current limit; SHDN pulled up to VIN by 100 kΩ on the module, disabled below 0.4 V when VIN is above 1.5 V; shutdown current under 100 µA typical; no pass-through when disabled; **no reverse-voltage protection** (The Pi Hut product page). Pin order along the edge (read from the module): SHDN, VIN, GND, VOUT. Mounted on the underside with its components toward the PCB (module turned over), so pad 1 is the hole at the far end of the row from where it would be with the components away. Input from VBAT |
| Pololu U3V40F9 9 V boost | Laser driver supply | Six ø1.02 mm holes at 2.54 mm pitch, 1.27 mm from the lower board edge and from the first side edge (pins VIN and GND are duplicated, with EN and VOUT); board 15.2 x 15.2 mm, 1.02 mm thick, components up to 4.5 mm high (Pololu dimension drawing, reg28a; drill guide DXF and STEP model downloaded). Input 1.3–9 V, 2.7 V minimum start-up; 30 kΩ pull-up from EN to VIN, disabled below 0.4 V; disabled current typically about 35 µA per volt on VIN (about 150 µA at 4.2 V); passes VIN to VOUT when disabled; reverse-voltage protection not mentioned (The Pi Hut product page). Input from VBAT (feeding it from the 5 V boost was considered and not adopted pending the driver's input current: the 5 V module's input limit is 1.2 A). Pin order along the edge (read from the module): EN, VIN, VIN, GND, GND, VOUT. Mounted on the underside with its components (one is 4.5 mm tall) away from the PCB |
| DFRobot DFR0819 RTC module (DS3231) | RTC | 22.5 x 21 mm, seven pins VCC, GND, SCL, SDA, INT, RST, 32K; 10 kΩ pull-ups to VCC on SCL, SDA, INT and 32kHz, 100 nF on VCC and VBAT, two mounting holes (DFR0819 schematic V1.0). DS3231 datasheet: temperature in registers 11h and 12h at 0.25 °C resolution, ±3 °C accuracy, updated every 64 s. Measured on the module (2026-10-08): pin pitch 2.54 mm, pin row 1.5 mm from its long edge, VCC and the first mounting hole both 3.0 mm from the end edge; two mounting holes 2.5 mm diameter, 15 mm apart, centred 2.2 mm from the edge opposite the pins; the module lies flat on its header with its back (the battery holder) facing away from the PCB so the cell can be replaced; overall height 8.5 mm. DFRobot's DFR0819 dimension drawing is not published. Footprint `DFRobot_DFR0819_RTC_1x07_P2.54mm`. The module's pull-ups are the only I2C pull-ups |
| Littelfuse MDCG-4-17-23 reed switch | Wake and shutdown (P2.12 to GND) | Axial glass switch, body 15.24 mm max x 2.28 mm max dia, 0.5 mm leads, 17–23 ampere-turn pull-in range (part-number suffix; datasheet LFSI-S-A0001309905-1 covers the MDCG-4 family); contact resistance 0.1 Ω max, carry 1.2 A, switching 0.5 A. Leads bent to a 20.32 mm hole spacing (the spacing already used on the bench). On a long edge of the board in the margin beside the PB2, body parallel to the edge. The magnet distance and orientation needed through the wall are **TBD** (bench test, #25) |
| Passives | See below | |

Passives:
- SHDN pull-down 4.7 kΩ to GND (P2.06).
- 9 V boost enable pull-down under about 3 kΩ (P2.08); a switched default-off arrangement is an alternative.
- Laser PLUS pull-down: value **TBD** from bench measurement (open-circuit level, input current at 3.3 V, turn-on threshold).
- Laser driver EN pull-down to GND (R7, 10 kΩ placeholder): value and polarity **TBD** from the driver's EN input specification.
- BAT_TS: 10 kΩ to GND.
- Battery sense: 100 kΩ / 100 kΩ divider (R4, R5) from VBAT to P1.19, plus a filter capacitor (C1, value **TBD**).
- Dock sense (decision of 2026-10-16; R8 and R9 100 kΩ, filter capacitor C2): a 100 kΩ / 100 kΩ divider from the USB_5V net (the receiver output at P1.07) to P2.35 (AIN5), plus a filter capacitor (value **TBD**, as for the battery sense). No firmware-readable signal tells whether the board is docked otherwise: the netlist has no charger status line, and the battery voltage alone cannot show it (on the 2026-10-09 dock run, 3663 mV at +0.03 A net and 3576 mV at -0.13 A net, about 0.5 Ω, against the cell's spread with state of charge). The ADC's scale in the board's driver is 0.8057 mV per count (3.3 V full scale for 4096 counts), and the battery divider's midpoint already reaches 2.1 V at 4.2 V, so the same divider is within range: 5.04 V (the receiver's high state) gives about 2.5 V, 4.4 V (the low state on a running board) about 2.2 V, and an absent receiver 0 V. Firmware (issue #24) treats a reading above about 1.5 V at the pin (3 V on USB_5V) as docked. The 200 kΩ load is about 25 µA at 5 V and only while the receiver is powered. P2.36 (AIN7) stays free.
- Supply decoupling at the laser driver's supply input (C5): **TBD** from bench measurement at the 1 A pulse. Pololu recommends at least 33 µF of electrolytic capacitance close to each boost module's input (C3 at the 5 V boost, C4 at the 9 V boost); the capacitors are to be ordered and their footprints added. The schematic carries C3 to C5 as placeholders with no footprint assigned.
- Test points (pads, 1.5 mm, top face at the far end of the board, short silkscreen names): GND (two), VBAT, +5V_CAM, +9V_LASER, VDD_3V3, PWR_BTN, LASER_PLUS (TP1–TP8).
- Off-state current contributions from vendor figures (not measured): PMIC about 15–22 µA; U1V11F5 under 100 µA
  typical with SHDN low, plus about 40 µA through its pull-up and the 4.7 kΩ pull-down at 4.2 V; U3V40F9 about
  150 µA disabled, plus VIN / (30 kΩ + R) through its EN network (about 135 µA with R = 1 kΩ). The sum is about
  0.45 mA, roughly six months from a full 2000 mAh cell (arithmetic, ignoring self-discharge). Switching the supply
  to the 9 V module would remove about 0.28 mA of that.
- The 5 V boost output must not connect to USB_5V, and the 9 V rail must not reach any 5 V net. The driver's own
  +5V pin is an output and stays unconnected.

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
  boost regulators (the U1V11F5 is stated to have no reverse-voltage protection; none is mentioned for the U3V40F9)
  and possibly the PB2.
- Use protected cells only (with a protection circuit). The low-battery cutoff is software; a cell without
  protection can be over-discharged if the software fails.
- Cell limits from the datasheet: charge 0–45 °C, discharge −20 to 60 °C, 4.2 V charge limit, 3.0 V end of discharge,
  1C maximum continuous discharge, not left on charge for more than 24 h.

## 7. Requirements from the 2026-10-07/08 discharge run

Accepted (2026-10-08):

- Bulk capacitance close to both boost inputs, for their start-up surge (parts to be ordered; section 4).
- Wide copper on VBAT: the `Power_VBAT` net class (1.5 mm tracks) covers it; the battery return is the GND pours.
- Test points on VBAT, +5V_CAM, +9V_LASER, VDD_3V3, GND (two), PWR_BTN (P2.12) and LASER_PLUS (section 4).
- A resettable fuse in series with BAT+ (section 3), with a wire link as the option to omit it.

Not adopted (2026-10-08):

- A way to power-cycle the PMIC from outside the sealed housing and a hardware undervoltage cutoff independent of Linux.
  If the system becomes unresponsive, the housing is opened and the battery disconnected; the user documentation
  states this.

Still a placement consideration:

- RTC module placement away from the SoC and the boost converters if its temperature is to represent the housing.

## 8. Open items

- Bench measurements: laser PLUS characterisation, the laser driver's EN input (polarity, threshold, internal pull) and
  its input current at 9 V (idle and during a pulse), driver behaviour at the disabled-boost pass-through voltage,
  decoupling at the 1 A pulse (including ground bounce on the shared return with the real cable), off-state current.
- Dock sense: **unverified** — what the PB2 does on USB_5V with no input (whether the pin ever carries a voltage from the board when running on the battery, which would read as docked) is not checked against the PB2 RevA schematic or on the bench; the maximum voltage the ADC pin tolerates is also not checked against a vendor document (the 3.3 V full scale is the driver's reported scale). A breadboard test of the divider on P2.35 with the dock on and off settles both.
- Choices: the default-off arrangement for the 9 V enable, the value of the driver EN pull-down, the divider filter
  capacitor value, the bulk capacitor parts and footprints, the J_LASER and other JST part numbers, and #26.
- Mechanical checks: PH header height, wire-bend space under the PH connectors against the battery, dongle clearance over
  the top-face test points and C1, the underside clearance of the flat-mounted fuse against the PB2 header pin tails.
