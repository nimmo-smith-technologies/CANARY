<!--
SPDX-License-Identifier: CC-BY-SA-4.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Bill of materials

Parts for one CANARY instrument and its dock, with the spacer set for a 50 mm sample path.

## Cost

Component cost for one instrument and dock, at prices paid in 2026:

| | Excluding VAT | Including VAT |
|---|---|---|
| With the pressure and temperature sensors | about **£750** | about £900 |
| Without them | about **£610** | about £730 |

This excludes shipping, tools, a 3D printer or print service, and a 3 A USB power bank. Prices vary by
supplier and over time.

Resistor, capacitor, connector, screw and filament packs are counted as whole packs. The circuit boards are counted
as one of each; board makers usually have a minimum batch.

## Housings, penetrators and sensors

Part numbers are [Blue Robotics](https://bluerobotics.com/) codes; the parts are also sold by distributors.

| Part | Part number | Qty | Use |
|---|---|---|---|
| 2" cast acrylic locking tube, 150 mm | BR-100230-151 | 2 | one per housing |
| 2" locking O-ring flange | BR-100276-998 | 2 | window ends |
| 2" acrylic end cap, blank | BR-100094 | 2 | windows |
| 2" aluminium flange cap, 2 x M10 holes | BR-100276-002 | 1 | laser housing, rear |
| 2" aluminium flange cap, 4 x M10 holes | BR-100276-004 | 1 | camera housing, rear |
| WetLink penetrator M10, 4.5 mm LC | BR-100870-045 | 2 | cable between the housings |
| Ping cable (4 x 24 AWG, 4.5 mm), by the metre | BR-100452 | 1 m | cable between the housings |
| M10 enclosure vent and plug | BR-100783 | 1 | laser housing |
| M10 pressure relief valve | BR-100804 | 1 | camera housing |
| Moisture-indicating silica gel desiccant bags | | 1 pack | fills the two desiccant cages |

The flanges and flange caps are supplied with grease, O-rings and the required fixings. The two sensors are listed
under [Optional](#optional).

## Laser and optics

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| Single-mode fibre-coupled 660 nm laser module, FC/APC | LT-660030-SM-FC | [LaserTree](https://lasertree.com/products/laser-tree-660nm-30mw-red-fiber-coupled-diode-lasers) | 1 |
| Achromatic doublet, 25.4 mm diameter, 50 mm focal length, coated 400–700 nm | variant D25.4F50 | [AliExpress](https://www.aliexpress.com/item/1005012478570106.html) | 1 |

Select the **FC/APC** connector option when ordering. The printed collimator is angled for it; the plain FC option
will not suit.

**The laser module is a Class 3B laser.**

Possible lens alternatives, not tried in the printed mount (their thicknesses differ, so the mount may need
adjusting): Thorlabs AC254-050-A; Edmund Optics 49-356.

## Camera, computer and storage

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| PocketBeagle 2 | 102110780 | Farnell | 1 |
| microSD card, 32 GB, V10 UHS-I | INMSDH32G-100V10 | Farnell | 1 |
| Mono global-shutter USB camera (OV9281), with its cable | Arducam B0332 | Amazon | 1 |
| USB WiFi adapter | TP-Link TL-WN725N | Amazon | 1 |
| USB-C OTG converter shim | 104804 | The Pi Hut | 1 |

The camera's own cable is trimmed to length and fitted with a 5-pin JST PH connector.

## Circuit boards

| Part | Design files |
|---|---|
| Camera-housing PCB | [`hardware/electronics/camera-pcb/`](../hardware/electronics/camera-pcb/) |
| Laser driver PCB | [`hardware/electronics/laser-driver/`](../hardware/electronics/laser-driver/) |

Components, with values and references: [laser driver parts list](../hardware/electronics/laser-driver/parts-list.md)
and [netlist and design notes](../hardware/electronics/netlist-and-bom-draft.md).

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| 5 V step-up regulator | Pololu U1V11F5 | The Pi Hut | 1 |
| DS3231 clock module | DFRobot DFR0819 | The Pi Hut | 1 |
| CR1220 coin cell | | | 1 |
| Male 40-pin header (for the PocketBeagle 2) | | The Pi Hut | 2 |
| Reed switch | MDCG-4-17-23 | Farnell | 1 |
| Resettable fuse | MF-RHT200/32-2 | Farnell | 1 |
| NPN transistor | BC337-25 | Farnell | 1 |
| NPN transistor | BC547B | Farnell | 2 |
| Dual op-amp, DIP-8 | LM358 | Farnell | 1 |
| Schottky diode | 1N5819 | Farnell | 1 |
| Resistor kit | | The Pi Hut | 1 |
| Ceramic capacitor pack | | The Pi Hut | 1 |
| 100 µF 16 V electrolytic capacitor (from a capacitor kit) | | The Pi Hut | 2 |
| JST PH 2.0 mm connector kit | | The Pi Hut | 1 |

## Battery

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| LiPo cell, 2000 mAh, 3.7 V, protected | LP803860 | The Pi Hut | 1 |
| JST PH 2-pin lead (battery pigtail) | | The Pi Hut | 1 |

The battery input has no reverse-polarity protection.

## Dock

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| Wireless charging module, 5 V 1 A (receiver and transmitter) | DFRobot DFR0362 | The Pi Hut | 1 |
| 12 V step-up regulator | Pololu U3V16F12 | The Pi Hut | 1 |
| USB-A male to bare-wire leads, 22 AWG | | Amazon | 2 |
| 100 µF 16 V electrolytic capacitor, from the same kit (step-up input) | | The Pi Hut | 1 |

The receiver coil and board go in the camera housing; the rest forms the dock. The two USB leads go to two ports of a
3 A USB power bank (not included).

## Printed parts

Files and quantities: [`hardware/mechanical/exports/print/`](../hardware/mechanical/exports/print/README.md).

| Material | Parts | Amount |
|---|---|---|
| PETG | external parts and the dock | one 1 kg spool |
| PLA | internal parts and the printed bench tools | one 1 kg spool |

PLA softens at about 55–60 °C.

## Screws, nuts and magnet

All screws are M3.

| Where | Screws | Nuts | Length |
|---|---|---|---|
| Collimator and laser frame to the window flange | 4 | | 12 mm |
| Collimator clamp and focus | 5 | 5 | 10 mm |
| Laser module clamp | 2 | 2 | 10 mm |
| Laser board clamp | 1 | 1 | 10 mm |
| Camera mount to the rear flange cap | 4 | | 10 mm |
| Camera cage to the window flange | 4 | | 8 mm |
| Lifting clamps | 2 | 2 | 12 mm |
| Dock halves | 3 | 3 | 12 mm |

| Part | Part number | Supplier | Qty |
|---|---|---|---|
| Screw and nut mounting kit | | The Pi Hut | 1 |
| Magnet, NdFeB shallow pot, 13 x 4.5 mm (on/off) | E763NEO | Farnell | 1 |

## Optional

| Part | Qty | Use |
|---|---|---|
| Bar30 pressure sensor (BR-100586) | 1 | depth, camera housing |
| Celsius temperature sensor (BR-107362) | 1 | water temperature, camera housing |
| M10 WetLink penetrator blank (BR-100434-010) | 1 per sensor left out | closes the unused hole |
| Printed 25 mm and 12.5 mm spacer spines | 2 of each | shorter sample paths, for turbid water |
| Printed ballast clamps | 2 | ballast and feet |
| M12 x 40 hex bolts, nuts and washers | 4 | for the ballast clamps |

## Tools

| Tool | Part number | Need |
|---|---|---|
| Hand vacuum pump with gauge and plug, for leak testing | BR-100297 | essential |
| Crimping pliers for JST PH contacts | Engineer PA-09 | essential |
| WetLink penetrator assembly block | BR-100686 | recommended |
| WetLink plug wrench, 11 mm | BR-100369-011 | recommended |
| WetLink bulkhead wrench, M10 | BR-100977-010 | recommended |

### Printed bench tools

Needed to collimate the laser and to check the reconstruction offset. All in PLA; the files are in
[`exports/print/bench-tools/`](../hardware/mechanical/exports/print/README.md#bench-tools-not-part-of-the-instrument).

| Tool | File | Qty |
|---|---|---|
| Collimation trough | `flange_trough.stl` | 1 |
| Slit target for the trough | `flange_trough_slit_target.stl` | 1 |
| Flange wedge for the trough | `flange_wedge.stl` | 2 |
| Offset check target | `offset_target.stl` | 1 |

### Other

Also assumed: a soldering iron, a multimeter, screwdrivers, hex keys, wire strippers, and a 3D printer or an online print service.
