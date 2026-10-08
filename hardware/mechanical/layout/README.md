<!--
SPDX-License-Identifier: CERN-OHL-S-2.0
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
-->

# Camera housing layout study (2D)

`camera_housing_layout_2d.FCStd` (FreeCAD 1.1.4) holds two 2D views of the camera housing interior, drawn with Draft
rectangles, circles and lines that are driven by the `Params` spreadsheet. Change a value there and the drawing updates.

- **CrossSection:** a slice through the RTC, looking along the tube axis: the bore at the minimum (48.0 mm) and nominal
  (49.5 mm) internal diameter, the PCB above the axis with the PB2 on top, the RTC under it, and the battery at its
  lowest position in the minimum bore.
- **SideView:** along the tube, bulkhead inner face at x = 0 and the far end at the usable length: PCB, PB2, RTC, the two
  boost modules, a placeholder for the PH connectors, and the battery.

Status (2026-10-08): first layout study. The PB2 height above the PCB (13.6 mm) and the PH header height (6.0 mm) are
unverified; the wireless receiver, desiccant sachet and camera module are not drawn yet.
