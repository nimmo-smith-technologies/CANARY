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
│   ├── assembly/       top-level FreeCAD assembly
│   ├── parts/          CANARY's own parts: Python scripts and the FreeCAD files they write
│   ├── vendor/         third-party reference parts, not CANARY IP
│   ├── exports/print/  the files to print, with quantities
│   └── make_print_set.py
└── electronics/
    ├── camera-pcb/     KiCad project: the board in the camera housing
    ├── laser-driver/   KiCad project: the board in the laser housing, with its simulation
    ├── libraries/      project symbols and footprints
    └── exports/        Gerber and drill files
```

## Toolchain

| Component                 | Tool    | Version                      |
|---------------------------|---------|------------------------------|
| Mechanical CAD & assembly | FreeCAD | files saved with 1.1         |
| PCB and schematics        | KiCad   | 10 (files do not open in 8)  |

FreeCAD files are not always forward or backward compatible, and assembly links are sensitive to changes between
versions. KiCad files saved by a newer major version do not open in an older one.

## Working with the mechanical files

**To print the instrument**, use [`mechanical/exports/print/`](mechanical/exports/print/README.md). Nothing else is needed.

**To change a part**, edit its script in `mechanical/parts/` and run it with FreeCAD; the command is at the top of
each script. The script writes the `.FCStd` file and STL files into `mechanical/exports/stl/`, which git ignores.
Then run `python3 mechanical/make_print_set.py` to refresh the print set, and commit the script, the `.FCStd` file and
the print files together. The print set script needs every part's STL files, so a fresh clone must run all the part
scripts first.

**Assembly links** use relative paths. Keep the folder structure intact; if files must move, use FreeCAD's own file
management so that the links are updated.

**Vendor parts** in `mechanical/vendor/` are reference geometry from Blue Robotics and BeagleBoard.org, under their own
licences (see the licence file in each subfolder). Do not modify them: if a newer version is needed, replace the file
and say so in the commit message.

## Working with the electronics files

Each board has its own README: [camera-housing board](electronics/camera-pcb/README.md) and
[laser driver board](electronics/laser-driver/README.md). Both use the libraries in `electronics/libraries/`. After a
change, run ERC and DRC and commit new Gerber files with the source.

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
