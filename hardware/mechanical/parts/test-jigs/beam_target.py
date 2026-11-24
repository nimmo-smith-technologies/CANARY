# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Beam target for the flange trough (issues #43 and #5): a solid disc that stands in a target groove of the trough, with RAISED markings on the face towards the laser, so that
the collimated beam's spot can be photographed on it and measured. A bench check of the beam diameter (to confirm the eye-safety figures), not part of the collimation procedure
that end users follow, and not part of the instrument.

The outline is the slit target's (flange_trough.py: a disc of r 29.0 and the two lugs, 2.5 mm thick), so it fits every target groove. The disc has no window: the beam lands on the
face towards the laser (-X, the 'rear'), which carries the markings; put it in a target groove well away from the laser flange (2A or further), so that a camera can see the face
from the laser side at an angle over the trough's open top. The camera flange is not needed for this.

All dimensions in mm, built by FreeCAD 1.1.4 in headless mode. The target is built with its groove's mid-plane at X = 0, as the slit target is: the rear face is at X = -1.25 and
the markings stand EMBOSS (0.6 mm) proud of it. The markings are laid out as seen by a viewer on the laser side looking along +X, with u to the viewer's right (that is -Y) and
v up (+Z), and the origin on the optical axis. They are for a program to find, not for people to read, so there is no text, and the beam's own area is left clear:

  crosses   eight crosses (arms 4.8 mm long, 0.8 mm wide) on a square frame of side 32 mm centred on the axis: four at the corners (u, v = +-16) and four at the middles of the
            sides ((+-16, 0) and (0, +-16)). The four corner crosses give the perspective transform (a homography) from an oblique photograph to the target plane, and the scale
            (32.0 mm between neighbouring corner crosses, to be checked with callipers on the printed part); the four side crosses are a check on it (their positions should come
            out within a fraction of a millimetre) and on lens distortion. The optical axis is the frame's centre, so the beam's centroid is read against it.
  arrow     a triangle (3.6 mm wide, 4 mm tall) above the top cross, apex up: the one asymmetric mark, which tells the program which way up the target is.

Nothing is within 13 mm of the axis, so the whole beam (the design 9 mm at 1/e^2, the vendor's NA giving about 11 mm) and its wings fall on clean face. All the markings are within 25 mm
of the axis, so they stand in the open space in front of the face and clear the trough's land (r 25.7).

Print with the marked (rear) face UP, in white matt filament (PLA is fine: this is a bench part, and the spot must show on it), then ink the raised markings black with a stamp pad,
roller or marker. The beam is not powerful enough to mark or warm a white print noticeably in a few seconds.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD beam_target.py
Writes beam_target.FCStd and ../../exports/stl/test-jigs/beam_target.stl (print copy in print/), and a check image beam_target_check.png next to this script if matplotlib is found.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))

# ---- the outline: the same as the slit target in flange_trough.py ------------------------------------------------------------
LUG_R, LUG_HALF_H = 31.75, 7.1
TGT_T = 2.5
TGT_R = 29.0

# ---- the markings -----------------------------------------------------------------------------------------------------------
EMBOSS = 0.6                    # height of the raised markings above the rear face
LINE_W = 0.8                    # width of the cross arms
FRAME = 16.0                    # the crosses are on a square of side 2 x FRAME = 32 mm
CROSS_HALF = 2.4                # their arms' half-length
ARROW_W, ARROW_H, ARROW_BASE_V = 3.6, 4.0, 19.8       # the triangle: base width, height, and v of its base (apex up)
MAX_R = 25.0                    # the markings stay within this distance of the axis: the trough's land is at r 25.7

T = TGT_T / 2.0


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def mark_box(u0, u1, v0, v1):
    """A raised rectangle on the rear face, in the viewer's u (right) and v (up): from EMBOSS proud of the face to 0.1 mm inside it (so that it fuses to the disc)."""
    return box(-T - EMBOSS, -T + 0.1, -u1, -u0, v0, v1)


def mark_cross(cu, cv):
    w = LINE_W / 2.0
    return mark_box(cu - CROSS_HALF, cu + CROSS_HALF, cv - w, cv + w).fuse(mark_box(cu - w, cu + w, cv - CROSS_HALF, cv + CROSS_HALF))


def mark_arrow():
    pts = [(0.0, ARROW_BASE_V + ARROW_H), (-ARROW_W / 2.0, ARROW_BASE_V), (ARROW_W / 2.0, ARROW_BASE_V)]
    wire = Part.makePolygon([V(-T - EMBOSS, -u, v) for u, v in pts] + [V(-T - EMBOSS, -pts[0][0], pts[0][1])])
    sh = Part.Face(wire).extrude(V(EMBOSS + 0.1, 0, 0))
    if sh.Volume < 0:                                            # the face's normal ran against the extrusion: turn the solid right way out
        sh = sh.reversed()
    return sh


def make_blank():
    """The disc and its lugs, solid."""
    s = cyl_x(-T, T, 0.0, 0.0, TGT_R)
    return s.fuse(box(-T, T, TGT_R - 3.0, LUG_R, -LUG_HALF_H, LUG_HALF_H)).fuse(box(-T, T, -LUG_R, -(TGT_R - 3.0), -LUG_HALF_H, LUG_HALF_H))


def make_marks():
    """[(name, solid)]: the eight crosses and the arrow."""
    marks = []
    for su, sv in ((-1, 1), (1, 1), (-1, -1), (1, -1)):
        marks.append(("corner u%+d v%+d" % (su, sv), mark_cross(su * FRAME, sv * FRAME)))
    for cu, cv in ((-FRAME, 0.0), (FRAME, 0.0), (0.0, FRAME), (0.0, -FRAME)):
        marks.append(("side u%+.0f v%+.0f" % (cu, cv), mark_cross(cu, cv)))
    marks.append(("arrow", mark_arrow()))
    return marks


def make_target():
    blank = make_blank()
    marks = make_marks()
    proud_box = box(-T, T, -TGT_R, TGT_R, -TGT_R, TGT_R)        # the disc's slab: what is outside it is standing proud of the face
    for name, mk in marks:
        r = max(math.hypot(v.Point.y, v.Point.z) for v in mk.Vertexes)
        print("%-18s farthest point %.2f mm from the axis, volume %.2f mm3" % (name, r, mk.Volume))
        assert mk.Volume > 0, name
        assert r < MAX_R, "%s reaches %.2f mm from the axis" % (name, r)
    tool = marks[0][1].multiFuse([m for n, m in marks[1:]])
    blank_volume = blank.Volume                                  # taken first: removeSplitter below changes the volume that 'blank' reports
    target = blank.copy().fuse(tool.copy()).removeSplitter()
    added = target.Volume - blank_volume
    expect = tool.cut(proud_box).Volume
    assert expect > 0 and abs(added - expect) < 1e-3 * expect + 1e-3, "markings are not all on the face: %.3f added, %.3f expected" % (added, expect)
    return target, tool, blank_volume


def main():
    target, tool, blank_volume = make_target()
    assert target.isValid() and target.Volume > 0
    bb = target.BoundBox
    print("target volume %.0f mm3 (blank %.0f, raised markings %.1f)  size %.1f x %.1f x %.1f" % (target.Volume, blank_volume, target.Volume - blank_volume, bb.XLength, bb.YLength, bb.ZLength))
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("beam_target")
    obj = doc.addObject("Part::Feature", "beam_target")
    obj.Shape = target
    Mesh.export([obj], os.path.join(OUT_STL, "beam_target.stl"))
    # print copy: the marked rear face (at -X) up: rotate +90 about Y, then onto the bed
    sh = target.copy()
    sh.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)
    b = sh.BoundBox
    sh.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    po = doc.addObject("Part::Feature", "beam_target_print")
    po.Shape = sh
    path = os.path.join(OUT_STL, "print", "beam_target_print.stl")
    Mesh.export([po], path)
    m = Mesh.Mesh(path)
    print("print copy %.1f x %.1f x %.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "beam_target.FCStd"))
    trough_file = os.path.join(HERE, "flange_trough.FCStd")
    if os.path.exists(trough_file):                              # fits the trough's target grooves like the slit target does, the raised markings included
        d2 = FreeCAD.openDocument(trough_file)
        trough = d2.getObject("trough").Shape.copy()
        FreeCAD.closeDocument(d2.Name)
        pitch = (50.0 + 2.0 * 6.35 + 7.9) / 3.0
        for name, xc in (("2A", 16.0 + 2 * pitch + 8.2 / 2.0 + 1.5 + 2.8 / 2.0), ("4B", 16.0 + 5 * pitch - 8.2 / 2.0 - 1.5 - 2.8 / 2.0)):
            t = target.copy()
            t.translate(V(xc, 0, 0))
            print("in target groove %s: overlap with the trough %.4f mm3" % (name, trough.common(t).Volume))
    # the raised markings, drawn as seen from the laser side
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 8))
        for wire in target.slice(V(1, 0, 0), -T - EMBOSS / 2.0):
            pts = [(-p.y, p.z) for p in wire.discretize(Deflection=0.02)]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], "k-", lw=0.8)
        th = [i * math.pi / 90.0 for i in range(181)]
        ax.plot([TGT_R * math.cos(a) for a in th], [TGT_R * math.sin(a) for a in th], "-", color="0.6", lw=0.6)
        ax.set_aspect("equal")
        ax.set_title("beam_target: raised markings (section %.1f mm above the face), seen from the laser side (u right, v up), mm" % (EMBOSS / 2.0), fontsize=8)
        ax.set_xlim(-34, 34)
        ax.set_ylim(-30, 30)
        ax.grid(True, lw=0.2)
        fig.savefig(os.path.join(HERE, "beam_target_check.png"), dpi=110)
        print("check image written")
    except Exception as e:
        print("no check image: %s" % e)


main()
