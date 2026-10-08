<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Camera-housing PCB (KiCad 10)

KiCad 10.0.6 project for the single PCB in the camera housing (issues #16, #17, #18, #19). The requirements and
the draft netlist and BOM are in [../netlist-and-bom-draft.md](../netlist-and-bom-draft.md).

| File | Content |
|---|---|
| `canary-camera-pcb.kicad_pro` | Project settings |
| `canary-camera-pcb.kicad_sch` | Schematic (root sheet; sub-sheets to follow) |
| `canary-camera-pcb.kicad_pcb` | Layout (no outline yet) |
| `sym-lib-table`, `fp-lib-table` | Point to the project libraries in `../libraries/` |

Project symbols and footprints are in `../libraries/` (`canary.kicad_sym`, `canary.pretty`). Footprints for vendor
parts are drawn from the vendor drawings and cited in each footprint's description.

Licence: KiCad file formats have no comment syntax, so the licence (CERN-OHL-S-2.0) is stated in the title blocks
and for every file in [../REUSE.toml](../REUSE.toml).

## Checks and exports

The KiCad Flatpak is run headless. The Flatpak must be allowed to read the checkout, for example with
`--filesystem=$PWD`:

```
flatpak run --filesystem=$PWD --command=kicad-cli org.kicad.KiCad sch erc canary-camera-pcb.kicad_sch
flatpak run --filesystem=$PWD --command=kicad-cli org.kicad.KiCad pcb drc canary-camera-pcb.kicad_pcb
```

Generated outputs (Gerbers, BOM) go to `../exports/` and are committed alongside the source change that produced them.

## Status (2026-10-08)

Empty project: ERC reports no violations; DRC reports the missing board outline, as expected.
