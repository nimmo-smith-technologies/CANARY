<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Hardware

This folder contains the mechanical and electronic design files for CANARY.

All original design files are released under the CERN Open Hardware Licence
v2 – Strongly Reciprocal (CERN-OHL-S-2.0). If you distribute a modified
version of these designs, or a product built from them, you must release your
modifications under the same licence. See [LICENSING.md](../LICENSING.md) for
the full picture.

Third-party reference files in `mechanical/vendor/` are **not** covered by
this licence — they are subject to their own terms, noted in each vendor
subfolder.

---

## Folder structure

```
hardware/
├── mechanical/
│   ├── assembly/     top-level FreeCAD assembly file(s)
│   ├── parts/        CANARY's own designed parts (FreeCAD source)
│   ├── vendor/       third-party reference parts — not CANARY IP
│   │   └── blue-robotics/
│   └── exports/      generated outputs (STL, STEP) — do not hand-edit
│       ├── stl/
│       └── step/
└── electronics/
    ├── camera-pcb/   KiCad project: schematic and layout source files
    ├── libraries/    project symbols and footprints (canary.kicad_sym, canary.pretty)
    └── exports/      generated manufacturing outputs
        ├── gerbers/
        └── bom/
```

---

## Toolchain

| Component        | Tool                          | Version          |
|------------------|-------------------------------|------------------|
| Mechanical CAD & Assembly  | FreeCAD                       | 1.1.4            |
| PCB / schematics | KiCad                         | 10 (10.0.6)      |

Please use the versions listed above when working on these files — FreeCAD
files are not always forward or backward compatible, and assembly links are
sensitive to file format changes between versions. KiCad files saved by a newer
major version do not open in an older one.

---

## Working with the mechanical files

**Source files** are in `mechanical/parts/` and `mechanical/assembly/` — these
are the FreeCAD `.FCStd` files you open and edit.

**Exports** in `mechanical/exports/` are generated from the source files and
should not be hand-edited. If you modify a part, regenerate the relevant
export and commit both. STL files are for 3D printing; STEP files are for
sharing geometry with other CAD tools.

**Assembly links** in FreeCAD use relative paths. Keep the folder structure
intact — moving files outside of FreeCAD will break assembly references.
If you need to reorganise, use FreeCAD's file management tools so links are
updated correctly.

**Vendor parts** in `mechanical/vendor/blue-robotics/` are reference geometry
downloaded from the Blue Robotics website. They are provided for assembly
reference only and are subject to Blue Robotics' own licence terms (see
`mechanical/vendor/blue-robotics/LICENSE.md`). Do not modify them — if a
newer version of a vendor part is needed, replace the file and note the
change in your commit message.

---

## Working with the electronics files

[ To be completed as the electronics design develops. ]

---

## SPDX headers

Source files that support embedded metadata should carry an SPDX header:

```
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
```

FreeCAD `.FCStd` files do not support inline headers — the licence is
established by this README and the root `LICENSING.md` for all files in
`mechanical/parts/` and `mechanical/assembly/`.

---

## Contributing mechanical designs

Please contribute the **editable source files**, not just exported STL or STEP.
The reciprocal licence only works if recipients can actually study and modify
the design — exported geometry alone does not satisfy this. Note the FreeCAD
version and any non-standard workbenches used, so others can open your files.

For significant design decisions, add an ADR to `docs/decisions/` — see the
[decision index](../docs/decisions/INDEX.md) for existing records and the
format to follow.
