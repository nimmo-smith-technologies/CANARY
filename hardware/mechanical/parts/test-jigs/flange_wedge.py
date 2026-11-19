# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Lug wedges for the flange trough (flange_trough.py, issues #5 and #21): the flanges' lugs are 6.0 mm thick and the trough's grooves 8.2 mm wide, so each lug has a gap of
2.05 to 2.2 mm behind it (2.05 with the flange's face 0.15 mm off the groove's front wall, 2.2 with it against the wall), and the flange, with the units behind it hanging as a
cantilever, tilts back by that play. The wedge takes the play up.

One part, a half ring: a semicircle of OD 63.5 mm (the lugs' reach, 2 x 31.75), ID 58.8 mm (the collar's 58 mm and clearance), 2.0 mm thick, lying behind the flange's upper
half, above the trough's walls (which end at the flanges' mid-height). At each end a tapered tab drops into the lug slot and fills the gap behind the lug: 1.5 mm thick at its
lower end and 2.6 mm where it meets the ring, so that it goes in until it is as thick as the gap and then holds by friction (the ring then stands 2.5 to 3.5 mm above its lowest
position). The tabs are 7.0 mm long, 1.4 mm wide (r 30.2 to 31.6, clear of the fillets where the lugs meet the collar) and lie against the lug's lower half.

Local frame: X is the optical axis, the face that goes against the lugs' rear faces is the plane x = 0 and the body is behind it (x < 0); the ring's axis is the optical axis; Z is up and
the ring is the half above Z = 0. For a laser flange (window towards +X) that is how it stands in the trough; for a camera flange it is turned 180 degrees about Z. Print with the face
at x = 0 down (the print copy): no support is needed.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD flange_wedge.py
Writes flange_wedge.FCStd and the STLs (print copy in print/) into ../../exports/stl/test-jigs/, and prints the fit check against the vendor flange and the trough.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))

RING_OD, RING_ID, RING_T = 63.5, 58.8, 2.0      # the half ring: OD the lugs' (2 x 31.75), clear of the 58 mm collar, a little thinner than the gap behind the lugs
TAB_R0, TAB_R1 = 30.2, 31.6                     # the tabs' radial extent (the lugs' fillets end at r 30.0)
TAB_LEN = 7.0                                   # the lugs' lower half is 7.1 mm
TAB_T_LOW, TAB_T_HIGH = 1.5, 2.6                # thickness at the tab's lower end, and at the ring
GAP_TIGHT, GAP_LOOSE = 2.05, 2.2                # the gap behind a lug: the face 0.15 mm off the groove's wall, or against it


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def make_wedge():
    ro, ri = RING_OD / 2.0, RING_ID / 2.0
    ring = Part.makeCylinder(ro, RING_T, V(-RING_T, 0, 0), V(1, 0, 0)).cut(Part.makeCylinder(ri, RING_T + 2.0, V(-RING_T - 1.0, 0, 0), V(1, 0, 0)))
    ring = ring.common(box(-RING_T - 1.0, 1.0, -ro - 1.0, ro + 1.0, 0.0, ro + 1.0))
    s = ring
    for side in (-1.0, 1.0):
        # the tab's section in the x-z plane (a trapezoid, front face at x = 0), extruded across its radial extent along y
        pts = [V(0, 0, 0), V(0, 0, -TAB_LEN), V(-TAB_T_LOW, 0, -TAB_LEN), V(-TAB_T_HIGH, 0, 0), V(0, 0, 0)]
        face = Part.Face(Part.makePolygon(pts))
        tab = face.extrude(V(0, TAB_R1 - TAB_R0, 0))
        tab.translate(V(0, TAB_R0 if side > 0 else -TAB_R1, 0))
        s = s.fuse(tab)
    return s.removeSplitter()


def thickness_at(z):
    """The tab's thickness at height z (0 at the ring, -TAB_LEN at the lower end)."""
    return TAB_T_LOW + (TAB_T_HIGH - TAB_T_LOW) * (z + TAB_LEN) / TAB_LEN


def main():
    w = make_wedge()
    assert w.isValid() and w.Volume > 0
    bb = w.BoundBox
    print("wedge volume %.0f mm3, size %.1f x %.1f x %.1f" % (w.Volume, bb.XLength, bb.YLength, bb.ZLength))
    for gap in (GAP_TIGHT, GAP_LOOSE):
        # the tab goes down until its thickness at the groove's mouth (jig Z = 0) is the gap: the ring then stands this far above the lowest position
        lift = -(-TAB_LEN + TAB_LEN * (gap - TAB_T_LOW) / (TAB_T_HIGH - TAB_T_LOW))
        print("gap %.2f mm: the tab stops with %.1f mm of it in the slot (the ring %.1f mm above the walls' top); the tab's lower end is then %.1f mm below the axis" % (gap, TAB_LEN - lift, lift, TAB_LEN - lift))
    doc = FreeCAD.newDocument("flange_wedge")
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    obj = doc.addObject("Part::Feature", "wedge")
    obj.Shape = w
    Mesh.export([obj], os.path.join(OUT_STL, "flange_wedge.stl"))
    # print copy: the face at x = 0 on the bed (rotate +90 about Y takes +X to -Z), centred
    p = w.copy()
    p.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)
    b = p.BoundBox
    p.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    po = doc.addObject("Part::Feature", "wedge_print")
    po.Shape = p
    path = os.path.join(OUT_STL, "print", "flange_wedge_print.stl")
    Mesh.export([po], path)
    m = Mesh.Mesh(path)
    b = p.BoundBox
    print("print copy %.1f x %.1f x %.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (b.XLength, b.YLength, b.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "flange_wedge.FCStd"))


main()
