# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Cuvette base for the assembled instrument: a small block that stands on the table in the gap between the two windows and holds the bottom of the glass cuvette (cuvette_holder.py: 12.25 along the
optical axis, 12.50 across, 45 high, open top, 10 mm path) at the right height and place, with the instrument standing level on the dock and the laser rear stand. The instrument is lowered onto it (or the
base is slid in under the spines) and the cuvette is dropped into its pocket from above.

Heights: the instrument's axis is 45 mm above the table (the dock's and the stand's base, BASE_Z). The cuvette stands on the pocket's floor, which is 22.5 mm below the axis, half the cuvette's height, so
the imaged height (the axis) is half way up the cuvette whatever its exact height. The pocket is 4.0 deep; a foot of 48 mm along the axis (the windows' outer faces are 50 mm apart: 1 mm free each side)
finds the place along the axis between the windows. The foot is 34 wide across and its top is 24 mm below the axis, just under the spines' straps (which lie at least 20 mm from the axis, down to 23 mm
below it); the housing envelope's round rim (radius 28.15) stands 2.5 mm into the gap at each window, so the foot has a round relief (radius 28.65, from 3 mm in from each window face) cut across
its top at both ends. Above the foot a neck only as wide as the pocket and its walls (+-9.4 mm across) reaches up between the spines.

The pocket is the cuvette's outside size plus 0.2 mm a side, with two 0.3 mm ribs on its camera-side wall and two on its -Y wall that press the cuvette lightly against the laser-side wall and the +Y wall (the
same as cuvette_holder.py), so that it sits in the same place at every insertion. The beam, along the axis, is far above the base. A C is embossed on the camera-side end face of the foot.

Frame (as cuvette_holder.py): X is the optical axis, light towards +X (the laser at -X, the camera at +X), 0 at the middle of the gap between the windows; Y is horizontal across the instrument; Z is up with
the axis at Z = 0 and the table at Z = -45. Printed as it stands (the foot on the bed).

Run:  flatpak run --filesystem=<repo> --env=STAND_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD cuvette_base.py
Writes cuvette_base.FCStd and cuvette_base.stl into ../../exports/stl/stands/ (print copy in print/), and prints the fit checks against the spacer's spines and the housings' envelopes
(housing-spacer/housing_spacer.FCStd, run housing_spacer.py first).
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("STAND_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "stands"))
SPACER_FILE = os.path.normpath(os.path.join(HERE, "..", "housing-spacer", "housing_spacer.FCStd"))
FONT = next((f for f in ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(f)), None)

GAP = 50.0                                        # between the windows' outer faces (housing_spacer.py)
TABLE_Z = -45.0                                   # the dock's base (dock_halves.py BASE_Z), the laser rear stand's base

# the cuvette (cuvette_holder.py)
CUV_X, CUV_Y, CUV_H = 12.25, 12.50, 45.0
IMAGED_FRACTION = 0.5
POCKET_CLEAR = 0.2                                # a side
POCKET_DEPTH = 4.0
RIB_H, RIB_W = 0.3, 0.8
FLARE = 1.0                                       # lead-in at the pocket's top edges
FLOOR_Z = -CUV_H * IMAGED_FRACTION                # the pocket's floor: the cuvette's bottom stands here
TOP_Z = FLOOR_Z + POCKET_DEPTH

POCK_HX = CUV_X / 2.0 + POCKET_CLEAR
POCK_HY = CUV_Y / 2.0 + POCKET_CLEAR
WALL = 3.0
NECK_HX, NECK_HY = POCK_HX + WALL, POCK_HY + WALL
FOOT_HX = (GAP - 2.0) / 2.0                       # 24: 1 mm free from each window face
FOOT_HY = 17.0                                    # half the foot's width across the instrument (34 wide: it was 44 until 2026-12-01)
FOOT_TOP_Z = -24.0                                # the foot's top, just under the spines' straps (23 below the axis); it was 30.5 below until 2026-12-01
RIM_R, RIM_DEPTH, RIM_CLEAR = 28.15, 2.5, 0.5     # the housing envelope's round rim stands RIM_DEPTH into the gap at each window, out to RIM_R: the foot has a round relief round it
CHAMFER = 0.5
MARK_SIZE, MARK_H = 10.0, 0.6                     # the C on the camera-side end face
MARK_Z = (TABLE_Z + FOOT_TOP_Z) / 2.0


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def rect_wire(hx, hy, z):
    return Part.makePolygon([V(-hx, -hy, z), V(hx, -hy, z), V(hx, hy, z), V(-hx, hy, z), V(-hx, -hy, z)])


def make_base():
    foot = box(-FOOT_HX, FOOT_HX, -FOOT_HY, FOOT_HY, TABLE_Z, FOOT_TOP_Z)
    def on_side(e):                                                                             # an edge of one of the two long side faces (+-Y): top, bottom or an end
        return all(abs(v.Point.y - FOOT_HY) < 1e-6 for v in e.Vertexes) or all(abs(v.Point.y + FOOT_HY) < 1e-6 for v in e.Vertexes)
    bottom = lambda e: all(abs(v.Point.z - TABLE_Z) < 1e-6 for v in e.Vertexes)
    foot = foot.makeChamfer(CHAMFER, [e for e in foot.Edges if bottom(e) or on_side(e)])        # one chamfer on each: all four bottom edges (so the first layer's squash does not stand proud) and the other edges of the side faces
    xr = GAP / 2.0 - RIM_DEPTH - RIM_CLEAR                                                      # the relief for each window's rim: a cylinder about the axis, from xr outwards (a notch across the foot's top at each end)
    for x0 in (xr, -xr - 4.0):
        foot = foot.cut(Part.makeCylinder(RIM_R + RIM_CLEAR, 4.0, V(x0, 0, 0), V(1, 0, 0)))
    neck = box(-NECK_HX, NECK_HX, -NECK_HY, NECK_HY, FOOT_TOP_Z - 1.0, TOP_Z)
    s = foot.fuse(neck).removeSplitter()
    s = s.cut(box(-POCK_HX, POCK_HX, -POCK_HY, POCK_HY, FLOOR_Z, TOP_Z + 1.0))                  # the pocket
    ribs = [box(POCK_HX - RIB_H, POCK_HX + 0.1, y0, y1, FLOOR_Z, TOP_Z) for y0, y1 in ((-4.4, -4.4 + RIB_W), (3.6, 3.6 + RIB_W))]      # on the camera-side (+X) wall
    ribs += [box(cx - 0.5, cx + 0.5, -POCK_HY - 0.1, -POCK_HY + RIB_H, FLOOR_Z, TOP_Z) for cx in (-3.5, 3.5)]                           # on the -Y wall
    s = s.fuse(ribs).removeSplitter()
    flare = Part.makeLoft([rect_wire(POCK_HX + FLARE, POCK_HY + FLARE, TOP_Z), rect_wire(POCK_HX - RIB_H, POCK_HY - RIB_H, TOP_Z - (FLARE + RIB_H))], True)
    s = s.cut(flare)
    return s.fuse(camera_mark()).removeSplitter()


def camera_mark():
    """A C embossed on the camera-side end face of the foot (X = +FOOT_HX), upright and reading from the camera side."""
    assert FONT, "no font for the C"
    wires = [Part.Face(w) for w in Part.makeWireString("C", FONT, MARK_SIZE, 0)[0]]
    wires.sort(key=lambda f: -f.Area)
    glyph = wires[0]
    for hole in wires[1:]:
        glyph = glyph.cut(hole)
    bb = glyph.BoundBox
    glyph.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, 0))
    prism = glyph.extrude(V(0, 0, MARK_H + 0.5))
    prism = prism.transformGeometry(FreeCAD.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1))      # local (u, v, w) -> (Y, Z, X): reading towards +Y seen from +X
    prism.translate(V(FOOT_HX - 0.5, 0.0, MARK_Z))
    return prism


def make_cuvette():
    return box(-POCK_HX, -POCK_HX + CUV_X, POCK_HY - CUV_Y, POCK_HY, FLOOR_Z, FLOOR_Z + CUV_H)


def vol(a, b):
    return a.common(b).Volume


def to_spacer_frame(shape):
    """This frame to housing_spacer.py's: Z along the axis from the left window's outer face, X across (the spines at +-X), Y up."""
    s = shape.copy()
    s.transformShape(FreeCAD.Matrix(0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, GAP / 2.0, 0, 0, 0, 1))
    return s


def main():
    base = make_base()
    cuv = make_cuvette()
    assert base.isValid() and len(base.Solids) == 1
    bb = base.BoundBox
    print("base: valid %s, volume %.0f mm3 (%.1f g at 1.27 g/cm3), X %.1f to %.1f, Y %.1f to %.1f, Z %.1f to %.1f (%.1f tall)" % (
        base.isValid(), base.Volume, base.Volume * 1.27e-3, bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax, bb.ZLength))
    print("pocket %.2f x %.2f (the cuvette %.2f x %.2f, %.2f clearance a side; the ribs close it to %.2f x %.2f), floor %.2f below the axis (the cuvette %.1f high, imaged at %.0f %% of it), "
          "%.1f above the table" % (2 * POCK_HX, 2 * POCK_HY, CUV_X, CUV_Y, POCKET_CLEAR, 2 * POCK_HX - RIB_H, 2 * POCK_HY - RIB_H, -FLOOR_Z, CUV_H, 100 * IMAGED_FRACTION, FLOOR_Z - TABLE_Z))
    print("cuvette against the laser-side and +Y walls: overlap with the base %.3f mm3; its laser-side face is %.2f mm and its camera-side face %.2f mm from the middle of the gap (the windows are at +-%.1f)" % (
        vol(base, cuv), -POCK_HX, -POCK_HX + CUV_X, GAP / 2.0))
    print("foot %.0f along the axis in a %.0f mm gap (%.1f mm free each side); neck %.1f x %.1f above the foot's top at %.1f below the axis" % (
        2 * FOOT_HX, GAP, GAP / 2.0 - FOOT_HX, 2 * NECK_HX, 2 * NECK_HY, -FOOT_TOP_Z))
    try:
        doc = FreeCAD.openDocument(SPACER_FILE)
        placed = to_spacer_frame(base)
        for name in ("spine", "spine_2", "housing_left", "housing_right"):
            obj = doc.getObject(name)
            if obj is not None:
                sh = obj.Shape
                print("%-14s: overlap with the base %.3f mm3 (0 = clear), closest %.2f mm" % (name, vol(placed, sh), placed.distToShape(sh)[0]))
        FreeCAD.closeDocument(doc.Name)
    except Exception as e:
        print("spacer check skipped: %s" % e)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("cuvette_base")
    for name, shape in (("cuvette_base", base), ("cuvette_model", cuv)):
        doc.addObject("Part::Feature", name).Shape = shape
    doc.recompute()
    pr = base.copy()
    pr.translate(V(0, 0, -TABLE_Z))                                                            # the foot on the bed
    for fn, shape in ((os.path.join(OUT_STL, "cuvette_base.stl"), base), (os.path.join(OUT_STL, "print", "cuvette_base_print.stl"), pr)):
        o = doc.addObject("Part::Feature", "tmp")
        o.Shape = shape
        Mesh.export([o], fn)
        doc.removeObject(o.Name)
    m = Mesh.Mesh(os.path.join(OUT_STL, "print", "cuvette_base_print.stl"))
    print("print copy %.1f x %.1f x %.1f mm, foot down; mesh solid=%s non-manifold=%s facets=%d" % (pr.BoundBox.XLength, pr.BoundBox.YLength, pr.BoundBox.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.saveAs(os.path.join(HERE, "cuvette_base.FCStd"))


main()
