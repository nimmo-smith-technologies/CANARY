# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Rear stand for the laser housing: a small cradle that carries the laser housing's rear flange at the same height as the dock carries the camera housing's, so that the instrument, with the
camera housing in the dock, stands level on a table. It is the dock's cradle and tabs (tx_coil_holder.py) without the coil pocket and electronics: a block under the flange (as long as the flange,
21.5 mm) with the concave seat of radius 29.2 (tube 29.0 + 0.2) for +-60 degrees about the bottom, and the two tabs that drop into the flange's two lower recesses (at 45 degrees either side of the
bottom, 3.5 to 6.0 mm from the flange's outer face), which fix the housing's roll and its place along the tube. The base is BASE_Z = -45 mm below the axis, the same as the dock's (dock_halves.py), so the
axis is level when both stand on the same surface. The height is fixed (no adjustment).

The stand assumes that the laser housing's rear flange is the same part as the camera housing's bulkhead flange (the Blue Robotics flange, BR-102922-004) with the same recesses: to be checked on the
real housing.

Frame (as the dock): X is the housing tube's axis, 0 at the rear flange's outer face and increasing into the housing; Y is horizontal; Z is up; the axis is at the origin and the stand is under it.
Printed with the flange end (X = 0) flat on the bed, as the dock is (the tube's axis vertical: every layer is an arc of the cradle's contour, the tabs have a short bridge).

Run:  flatpak run --filesystem=<repo> --env=STAND_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD laser_rear_stand.py
Writes laser_rear_stand.FCStd and laser_rear_stand.stl into ../../exports/stl/stands/ (print copy in print/), and prints the fit checks against the tube and the flange model.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("STAND_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "stands"))
DOCK = os.path.normpath(os.path.join(HERE, "..", "dock"))
os.environ["DOCK_DIR"] = DOCK                      # tx_coil_holder.py finds the flange model from this

# the dock's cradle, tabs and flange numbers
_g = {"__name__": "txh"}
exec(compile(open(os.path.join(DOCK, "tx_coil_holder.py")).read().rsplit("\nmain()", 1)[0] + "\n", "tx_coil_holder.py", "exec"), _g)
TUBE_R, FACE_R, FLANGE_LEN = _g["TUBE_R"], _g["FACE_R"], _g["FLANGE_LEN"]
CRADLE_HALF_DEG = 60.0

LEN = FLANGE_LEN                                  # the block's length: from the flange's outer face to its inner face
HALF_W = 30.0                                     # wider than the seat's rim points (+-25.3), so the block has a flat on each side
BASE_Z = -45.0                                    # the dock's base (dock_halves.py BASE_Z): the same height
CHAMFER = 0.5                                     # on the outer edges of the end faces and the side faces, as the dock
Z_RIM = -FACE_R * math.cos(math.radians(CRADLE_HALF_DEG))
Y_EDGE = FACE_R * math.sin(math.radians(CRADLE_HALF_DEG))


def cyl_x(r, x0, x1):
    return Part.makeCylinder(r, x1 - x0, V(x0, 0, 0), V(1, 0, 0))


def profile():
    a, b = V(0, -HALF_W, BASE_Z), V(0, HALF_W, BASE_Z)
    c, d = V(0, HALF_W, Z_RIM), V(0, Y_EDGE, Z_RIM)
    e, f = V(0, -Y_EDGE, Z_RIM), V(0, -HALF_W, Z_RIM)
    edges = [Part.LineSegment(a, b).toShape(), Part.LineSegment(b, c).toShape(), Part.LineSegment(c, d).toShape(),
             Part.Arc(d, V(0, 0, -FACE_R), e).toShape(), Part.LineSegment(e, f).toShape(), Part.LineSegment(f, a).toShape()]
    return Part.Face(Part.Wire(edges))


def make_stand(tabs=True):
    prism = profile().extrude(V(LEN, 0, 0))
    edges = []
    for e in prism.Edges:
        xs = [v.Point.x for v in e.Vertexes]
        ys = [v.Point.y for v in e.Vertexes]
        if all(abs(x) < 1e-6 for x in xs) or all(abs(x - LEN) < 1e-6 for x in xs) or all(abs(abs(y) - HALF_W) < 1e-6 for y in ys):
            edges.append(e)
    s = prism.makeChamfer(CHAMFER, edges)
    if tabs:
        for sign in (-1, 1):
            s = s.fuse(_g["make_tab"](sign))
    return s.removeSplitter()


def vol(a, b):
    return a.common(b).Volume


def main():
    stand = make_stand()
    plain = make_stand(tabs=False)
    assert stand.isValid() and len(stand.Solids) == 1
    bb = stand.BoundBox
    print("stand: valid %s, volume %.0f mm3 (%.1f g at 1.27 g/cm3), X %.1f to %.1f, Y %.1f to %.1f, Z %.1f to %.1f (base %.0f below the axis, as the dock)" % (
        stand.isValid(), stand.Volume, stand.Volume * 1.27e-3, bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax, -BASE_Z))
    tube = cyl_x(TUBE_R, -5.0, LEN + 5.0)
    print("body without the tabs: overlap with the tube %.3f mm3, closest %.2f mm (the seat stands %.2f off the tube)" % (vol(plain, tube), plain.distToShape(tube)[0], FACE_R - TUBE_R))
    try:
        fdoc = FreeCAD.openDocument(_g["FLANGE_FILE"])
        solid = [o for o in fdoc.Objects if getattr(o, "Shape", None) is not None and not o.Shape.isNull() and o.Shape.Solids][0].Shape
        fl = _g["flange_in_dock_frame"](solid)
        print("flange model: overlap with the stand %.3f mm3 (0 = clear), closest %.2f mm" % (vol(stand, fl), stand.distToShape(fl)[0]))
        for s in (-1, 1):
            tab = _g["make_tab"](s)
            print("tab at %+d deg: overlap with the flange %.3f mm3, distance to it %.2f mm" % (s * 45, vol(tab, fl), tab.distToShape(fl)[0]))
    except Exception as e:
        print("flange check skipped: %s" % e)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("laser_rear_stand")
    doc.addObject("Part::Feature", "laser_rear_stand").Shape = stand
    doc.recompute()
    pr = _g["to_print_frame"](stand)
    pb = pr.BoundBox
    pr.translate(V(-(pb.XMin + pb.XMax) / 2.0, -(pb.YMin + pb.YMax) / 2.0, -pb.ZMin))
    for fn, shape in ((os.path.join(OUT_STL, "laser_rear_stand.stl"), stand), (os.path.join(OUT_STL, "print", "laser_rear_stand_print.stl"), pr)):
        o = doc.addObject("Part::Feature", "tmp")
        o.Shape = shape
        Mesh.export([o], fn)
        doc.removeObject(o.Name)
    m = Mesh.Mesh(os.path.join(OUT_STL, "print", "laser_rear_stand_print.stl"))
    print("print copy %.1f x %.1f x %.1f mm, flange end down; mesh solid=%s non-manifold=%s facets=%d" % (pb.XLength, pb.YLength, pb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.saveAs(os.path.join(HERE, "laser_rear_stand.FCStd"))


main()
