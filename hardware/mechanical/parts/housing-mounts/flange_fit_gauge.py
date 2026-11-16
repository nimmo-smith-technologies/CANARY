# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Fit gauge for the camera cage in the window flange (BR-102922-998, issue #21): two printed parts that stand in for the camera cage and the camera board,
to check the clearances on a real flange before the cage is made.

  gauge_cage   a ring that bolts to the four M3 pad holes of the flange (on the inner face, tube side) and four posts that run forward along the axes
               between the pads, with the pilot holes for the 2.5 mm tapping screws that will hold the board.
  gauge_board  the camera board as a dummy: a 33.3 mm square plate with rounded corners (43 mm across the diagonal), 2 mm thick, turned 45 degrees with
               its 28 mm pattern of holes on the axes, and the 4 mm retaining piece on its front (22 x 10 mm, a 9 mm window over the sensor, pilot holes
               for the two lens-holder screws 18 mm apart).

Axes (the flange's own): Z is the optical axis, 0 at the flange's inner (tube side) face, 21.5 at its window face; the pads' M3 holes are at (+-15.2, +-15.2).
Ring z -3 to 0, posts z 0 to 13.5, board z 13.5 to 15.5 (its corners keep about 1 mm to the cone), retainer z 15.5 to 19.5 (2 mm behind the window).
The sensor surface is then at z 16.0 (0.5 mm proud of the board's front), 5.5 mm behind the window.

What to look for on the real flange: the ring seats flat on the pads and its M3 holes line up; the posts stand in the gaps between the pads and clear the pads and the
bore wall; the dummy board drops on to the posts, turns freely to its position without touching the pads and clears the cone; the ring turns up in the tube
(its outside is 47.6 mm; the tube's bore is 48.0 to 49.5). The script checks the overlap of each part with the flange CAD and prints the closest distances.

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD flange_fit_gauge.py
Writes flange_fit_gauge.FCStd and one STL per part into ../../exports/stl/housing-mounts/ (plus print-oriented copies in print/).
Dimensions in mm, from the vendor CAD of the flange (which Alex has confirmed against the manufactured parts).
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

# ---- the flange (vendor CAD) --------------------------------------------------------------------------------------------
PAD_HOLE = 15.2                  # the M3 holes at (+-PAD_HOLE, +-PAD_HOLE): a 30.4 mm square
WINDOW_FACE = 21.5               # z of the window face (the window cap's rear face)
BORE_R = 23.0                    # the bore, from z 0 to 15, then a cone to r 19 at z 19.4

# ---- the cage -------------------------------------------------------------------------------------------------------------
RING_R, RING_T, RING_OPEN_R = 23.8, 3.0, 15.0    # outside 47.6 mm; the opening leaves the board's back free for the wires
M3_CLEAR = 3.4
POST_R, POST_AXIS_R = 2.5, 19.8                   # the posts stand on the axes where the board's 28 mm holes are, when it is turned 45 degrees
BOARD_BACK, BOARD_T = 13.5, 2.0
PILOT_D, PILOT_DEPTH = 2.1, 8.0                   # for the 2.5 mm tapping screws (to check against the kit)

# ---- the camera board (Arducam B0332 after cutting off its outer frame) and the retaining piece --------------------------------
BOARD_SIDE, BOARD_DIAG = 33.3, 43.0               # square with rounded corners; across the diagonal
BOARD_HOLE_SQUARE, BOARD_HOLE_D = 28.0, 2.8
RET_L, RET_W, RET_T = 22.0, 10.0, 4.0
RET_WINDOW_D = 9.0
LENS_HOLDER_PITCH, LENS_HOLDER_PILOT = 18.0, 1.5


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_z(z0, z1, x, y, r):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def corner_radius():
    """Radius of the board's corners that gives BOARD_DIAG across the diagonal: side * sqrt(2) - 2 r (sqrt(2) - 1)."""
    return (BOARD_SIDE * math.sqrt(2.0) - BOARD_DIAG) / (2.0 * (math.sqrt(2.0) - 1.0))


def make_cage():
    s = cyl_z(-RING_T, 0.0, 0, 0, RING_R).cut(cyl_z(-RING_T - 0.1, 0.1, 0, 0, RING_OPEN_R))
    for sx in (1, -1):
        for sy in (1, -1):
            s = s.cut(cyl_z(-RING_T - 0.1, 0.1, sx * PAD_HOLE, sy * PAD_HOLE, M3_CLEAR / 2.0))
    for ang in (0, 90, 180, 270):
        x, y = POST_AXIS_R * math.cos(math.radians(ang)), POST_AXIS_R * math.sin(math.radians(ang))
        post = cyl_z(-RING_T / 2.0, BOARD_BACK, x, y, POST_R)
        post = post.cut(cyl_z(BOARD_BACK - PILOT_DEPTH, BOARD_BACK + 0.1, x, y, PILOT_D / 2.0))
        s = s.fuse(post)
    return s.removeSplitter()


def make_board():
    r = corner_radius()
    plate = box(-BOARD_SIDE / 2, BOARD_SIDE / 2, -BOARD_SIDE / 2, BOARD_SIDE / 2, BOARD_BACK, BOARD_BACK + BOARD_T)
    plate = plate.makeFillet(r, [e for e in plate.Edges if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-6
                                 and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-6])
    h = BOARD_HOLE_SQUARE / 2.0
    for sx in (1, -1):
        for sy in (1, -1):
            plate = plate.cut(cyl_z(BOARD_BACK - 0.1, BOARD_BACK + BOARD_T + 0.1, sx * h, sy * h, BOARD_HOLE_D / 2.0))
    front = BOARD_BACK + BOARD_T
    ret = box(-RET_L / 2, RET_L / 2, -RET_W / 2, RET_W / 2, front, front + RET_T)
    ret = ret.cut(cyl_z(front - 0.1, front + RET_T + 0.1, 0, 0, RET_WINDOW_D / 2.0))
    for sx in (1, -1):
        ret = ret.cut(cyl_z(front - 0.1, front + RET_T + 0.1, sx * LENS_HOLDER_PITCH / 2.0, 0, LENS_HOLDER_PILOT / 2.0))
    s = plate.fuse(ret).removeSplitter()
    s.rotate(V(0, 0, 0), V(0, 0, 1), 45.0)                # the board's edges now pass between the pads, its holes lie on the axes
    return s


def load_flange():
    doc = FreeCAD.openDocument(FLANGE_FILE)
    shape = [o for o in doc.Objects if o.TypeId == "Part::Feature"][0].Shape.copy()
    FreeCAD.closeDocument(doc.Name)
    return shape


def main():
    parts = {"gauge_cage": make_cage(), "gauge_board": make_board()}
    doc = FreeCAD.newDocument("flange_fit_gauge")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-12s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f  z %.1f to %.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength, bb.ZMin, bb.ZMax))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "flange_fit_gauge_%s.stl" % name.replace("gauge_", "")))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "flange_fit_gauge.FCStd"))
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    for name, flip in (("gauge_cage", True), ("gauge_board", False)):         # cage: ring face down; board: back face down (as built)
        sh = parts[name].copy()
        if flip:
            sh.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "flange_fit_gauge_%s_print.stl" % name.replace("gauge_", ""))
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        print("print %-12s %5.1f x %5.1f x %5.1f; mesh solid=%s non-manifold=%s facets=%d" % (
            name, sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "flange_fit_gauge.FCStd"))
    # checks against the flange CAD: overlap volume (0 = clear) and the closest distance
    flange = load_flange()
    print("corner radius of the board %.2f mm (across the diagonal %.1f mm)" % (corner_radius(), BOARD_DIAG))
    for name, shape in parts.items():
        common = flange.common(shape).Volume
        dist = flange.distToShape(shape)[0] if common < 1e-6 else 0.0
        print("%-12s vs flange: overlap %.3f mm3, closest distance %.2f mm" % (name, common, dist))
    board = parts["gauge_board"]
    cage = parts["gauge_cage"]
    posts = cage.cut(cyl_z(-RING_T - 0.1, 0.0, 0, 0, RING_R + 1.0))
    plate = board.common(box(-50, 50, -50, 50, BOARD_BACK - 0.1, BOARD_BACK + BOARD_T + 0.01))
    retainer = board.common(box(-50, 50, -50, 50, BOARD_BACK + BOARD_T + 0.01, BOARD_BACK + BOARD_T + RET_T + 0.1))
    for label, sh in (("posts", posts), ("board plate", plate), ("retaining piece", retainer)):
        print("%-16s closest distance to the flange %.2f mm" % (label, flange.distToShape(sh)[0]))
    for z in (0.0, 4.0, 8.0, 12.0):                      # the board's route in from the tube side: slid down the posts' axis to its place
        moved = plate.copy()
        moved.translate(V(0, 0, z - BOARD_BACK))
        print("board plate with its back face at z %4.1f: overlap %.3f mm3, closest %.2f mm" % (z, flange.common(moved).Volume, flange.distToShape(moved)[0]))
    print("board vs cage posts overlap %.3f mm3 (0 = the board sits on the posts)" % board.common(cage).Volume)
    # the ring in the tube (bore 48.0 min): outside radius
    print("ring outside diameter %.1f mm; pad holes at r %.1f mm" % (2 * RING_R, math.hypot(PAD_HOLE, PAD_HOLE)))


main()
