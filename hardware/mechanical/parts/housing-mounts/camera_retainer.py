# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Sensor retainer for the camera cage (issue #21): the 4 mm piece in front of the Arducam B0332 board that holds the sensor's sub-board, which is loose once the M12 lens
holder is off. It goes on the board's sensor side with the two screws that held the lens holder (1.8 mm self-tapping, 18 mm apart), which pass from the back of the board
into it, as they did into the fibre jig's camera head (fibre_jig.py, make_head_camera: the same rim, window and bosses).

Built in the cage's own frame (the flange's axes, Z the optical axis, 0 at the flange's inner face): the board's front face is at z 14.5, the retainer runs from there to
z 18.5 (3 mm behind the window at 21.5), so the sensor surface (0.5 mm proud of the board) is at z 15.0.

  rim    z 14.5 to 16.5: a 13 mm square ring, 1 mm wall (an 11 mm square opening), around the sensor, which stands in the opening; the board's face rests on its top.
  plate  z 16.5 to 18.5: the 13 mm square with a bar 24 mm long and 8 mm wide through it; a 9 mm round window over the sensor.
  bosses z 14.5 to 16.5: 5.5 mm diameter at +-9 mm (18 mm apart, along the board's x), on the bar, with ø1.5 pilot holes for the 1.8 mm screws, 3.5 mm deep (they stop 0.5 mm
         short of the front face, so no screw tip shows and the face stays clean; check against the screws' length: the board is 2 mm thick, so a screw longer than 5.5 mm bottoms out).

Print with the front face (the window side) on the bed: the rim and bosses stand up, the pilot holes open upward.

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD camera_retainer.py
Writes camera_retainer.FCStd and STLs into ../../exports/stl/housing-mounts/ (print copy in print/). Dimensions in mm.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MNT_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))
FLANGE_FILE = os.path.normpath(os.path.join(HERE, "..", "..", "vendor", "blue-robotics", "BR-102922-998_Rev_5.FCStd"))

BOARD_FRONT = 14.5                  # the board's front face (back 12.5, 2 mm thick)
RET_T, RIM_H = 4.0, 2.0
RIM_OUT, RIM_WALL = 13.0, 1.0       # as the jig's head
WINDOW_D = 9.0
EAR_PITCH, EAR_D, PILOT_D, PILOT_DEPTH = 18.0, 5.5, 1.5, 3.5
BAR_L, BAR_W = 24.0, 8.0
WINDOW_Z = 21.5                     # the window's rear face
SCREW_HEAD_POSITIONS = [(sx * 14.0, sy * 14.0) for sx in (1, -1) for sy in (1, -1)]
DOME_R_BASE, DOME_H = 2.45, 1.75    # the board's 2.5 mm screws (they stand on the board's front, z 14.5 to 16.25)


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_z(z0, z1, x, y, d):
    return Part.makeCylinder(d / 2.0, z1 - z0, V(x, y, z0), V(0, 0, 1))


def rounded_bar(length, width, z0, z1):
    s = box(-length / 2 + width / 2, length / 2 - width / 2, -width / 2, width / 2, z0, z1)
    s = s.fuse(cyl_z(z0, z1, -length / 2 + width / 2, 0, width)).fuse(cyl_z(z0, z1, length / 2 - width / 2, 0, width))
    return s


def make_retainer():
    z0, z1 = BOARD_FRONT, BOARD_FRONT + RET_T
    zr = BOARD_FRONT + RIM_H                                 # the top of the rim and bosses
    plate = rounded_bar(BAR_L, BAR_W, zr, z1).fuse(box(-RIM_OUT / 2, RIM_OUT / 2, -RIM_OUT / 2, RIM_OUT / 2, zr, z1))
    rim = box(-RIM_OUT / 2, RIM_OUT / 2, -RIM_OUT / 2, RIM_OUT / 2, z0, zr).cut(
        box(-RIM_OUT / 2 + RIM_WALL, RIM_OUT / 2 - RIM_WALL, -RIM_OUT / 2 + RIM_WALL, RIM_OUT / 2 - RIM_WALL, z0 - 0.1, zr + 0.1))
    s = plate.fuse(rim)
    for sx in (1, -1):
        s = s.fuse(cyl_z(z0, zr + 0.01, sx * EAR_PITCH / 2.0, 0, EAR_D))
    s = s.cut(cyl_z(z0 - 0.1, z1 + 0.1, 0, 0, WINDOW_D))
    for sx in (1, -1):
        s = s.cut(cyl_z(z0 - 0.1, z0 + PILOT_DEPTH, sx * EAR_PITCH / 2.0, 0, PILOT_D))
    merged = s.copy().removeSplitter()
    return merged if merged.isValid() else s


def domes():
    rs = (DOME_R_BASE ** 2 + DOME_H ** 2) / (2.0 * DOME_H)
    out = None
    for x, y in SCREW_HEAD_POSITIONS:
        d = Part.makeSphere(rs, V(x, y, BOARD_FRONT + DOME_H - rs)).common(cyl_z(BOARD_FRONT, BOARD_FRONT + DOME_H + 0.1, x, y, 2 * DOME_R_BASE))
        out = d if out is None else out.fuse(d)
    return out


def main():
    ret = make_retainer()
    assert ret.isValid() and ret.Volume > 0
    bb = ret.BoundBox
    print("retainer volume %.0f mm3, size %.1f x %.1f x %.1f, z %.1f to %.1f" % (ret.Volume, bb.XLength, bb.YLength, bb.ZLength, bb.ZMin, bb.ZMax))
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("camera_retainer")
    obj = doc.addObject("Part::Feature", "retainer")
    obj.Shape = ret
    Mesh.export([obj], os.path.join(OUT_STL, "camera_retainer.stl"))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "camera_retainer.FCStd"))
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    sh = ret.copy()
    sh.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)               # the front face on the bed
    bb = sh.BoundBox
    sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
    po = doc.addObject("Part::Feature", "retainer_print")
    po.Shape = sh
    path = os.path.join(print_dir, "camera_retainer_print.stl")
    Mesh.export([po], path)
    m = Mesh.Mesh(path)
    print("print retainer %.1f x %.1f x %.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength,
                                                                                      m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "camera_retainer.FCStd"))
    # checks: against the flange in place, the board's screw heads, and the window's gap
    flange = Part.Shape()
    fd = FreeCAD.openDocument(FLANGE_FILE)
    flange = [o for o in fd.Objects if o.TypeId == "Part::Feature"][0].Shape.copy()
    FreeCAD.closeDocument(fd.Name)
    common = flange.common(ret).Volume
    print("vs flange: overlap %.3f mm3, closest %.2f mm" % (common, flange.distToShape(ret)[0] if common < 1e-6 else 0.0))
    heads = domes()
    print("vs the board's screw heads: overlap %.3f mm3, closest %.2f mm" % (heads.common(ret).Volume, heads.distToShape(ret)[0]))
    print("front face at z %.1f: %.1f mm from the window's rear face (z %.1f); the sensor surface at z %.1f, %.1f mm behind it" % (
        bb.ZMax if False else BOARD_FRONT + RET_T, WINDOW_Z - (BOARD_FRONT + RET_T), WINDOW_Z, BOARD_FRONT + 0.5, WINDOW_Z - (BOARD_FRONT + 0.5)))
    # the sensor must stand clear in the rim's opening (11 mm square, 2 mm deep, the sensor 0.5 mm proud) and show through the 9 mm window
    print("rim opening %.0f mm square and %.0f mm deep; window %.0f mm; bosses %.0f mm apart, pilot %.1f mm deep from the board's face" % (
        RIM_OUT - 2 * RIM_WALL, RIM_H, WINDOW_D, EAR_PITCH, PILOT_DEPTH))


main()
