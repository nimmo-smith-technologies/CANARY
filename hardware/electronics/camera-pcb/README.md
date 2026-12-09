<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Camera-housing PCB

The main board, in the camera housing: 100 x 45 mm, two layers, through-hole parts. It carries the PocketBeagle 2,
the camera's 5 V boost regulator, the clock module, the reed switch, a resettable fuse and the connectors to the
battery, wireless receiver, camera, laser housing and the pressure and temperature sensors.

**Status:** revision 0.1. Boards have been assembled and run in the prototype instrument. The files here differ from
those boards in that lettering on the copper layers has been removed; they have not been manufactured in this form.
ERC and DRC report no violations.

**The battery input has no reverse-polarity protection.** Check the polarity of the battery lead before connecting it.

## Files

| File | Content |
|---|---|
| `canary-camera-pcb.kicad_pro` | Project settings (KiCad 10) |
| `canary-camera-pcb.kicad_sch` | Schematic |
| `canary-camera-pcb.kicad_pcb` | Layout |
| `sym-lib-table`, `fp-lib-table` | Point to the project libraries in [`../libraries/`](../libraries/) |
| [`../exports/gerbers/canary-camera-pcb-gerbers.zip`](../exports/gerbers/) | Gerber and drill files for a board maker |

Footprints for bought parts are drawn from the vendors' drawings, cited in each footprint's description.

## Parts and assembly

Parts and suppliers are in the [bill of materials](../../../docs/bom.md). The pin assignments, connectors and the
reasons for the component choices are in the [netlist and design notes](../netlist-and-bom-draft.md).

- The PocketBeagle 2 plugs face down onto two male headers, so its LEDs face away from the board.
- The boost regulator (U1V11F5), the fuse and the test points are on the underside. The regulator is mounted with
  its components towards the board.
- The silkscreen marks the battery pads, each connector's function and pin 1, and the test points.

## Checks and exports

The KiCad Flatpak runs headless; it must be allowed to read the checkout:

```
flatpak run --filesystem="$(dirname "$PWD")" --command=kicad-cli org.kicad.KiCad sch erc canary-camera-pcb.kicad_sch
flatpak run --filesystem="$(dirname "$PWD")" --command=kicad-cli org.kicad.KiCad pcb drc canary-camera-pcb.kicad_pcb
```

Manufacturing files go to [`../exports/`](../exports/) and are committed with the source change that produced them.

Licence: CERN-OHL-S-2.0. KiCad file formats have no comment syntax, so it is stated in the title blocks and in
[`../REUSE.toml`](../REUSE.toml).
