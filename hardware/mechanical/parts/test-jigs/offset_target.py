# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Offset target: the two-slit target of the collimation procedure (flange_trough.py: two 0.6 mm slits, 2.0 mm apart, 8 mm long, in a 0.8 mm membrane), made to stand in the
SAMPLE VOLUME of the assembled instrument, flat against the outside face of the camera's window. The Offset card on the Collimate page fits the slits' diffraction pattern, seen by
the camera with the laser on, for the distance from the sensor to the target: with the target on the window that distance is the reconstruction offset (the air equivalent of the
path from the sensor to the front of the sample volume).

Frame: housing_spacer.py's. Z is the housings' axis, 0 at the window's outer face and +Z into the sample volume; X is horizontal (across the spines), Y vertical (the spines' top
and bottom are +Y and -Y). The slits' contact face is Z = 0, which is the face that rests on the window and the plane whose distance from the sensor is measured: the membrane is at
Z 0 to 0.8 and the pocket in the rest of the plate is open to the sample volume. The slits are vertical (long in Y), with the pitch across X, as in the collimation target.

Outline (the collimation target is a disc of radius 29 with lugs, which does not fit between the spines and the window screws):
  plate   34 mm wide (X +-17.0: the spines' tips are at |X| 20, and the four screw heads under them have their inner edges at |X| 20.15), 63 mm high (Y +-31.5), 3.0 mm thick, with
          the slit window (14 x 10 mm pocket, membrane 0.8 mm) at the centre.
  holes   two round holes of diameter 7.2 at Y = +-25.4 (X = 0) for the window's two socket-head screws at the top and the bottom of the sample volume (heads 3.7 mm across, measured; their
          height, 2.5 mm in housing_spacer.py, is assumed), so that the plate lies flat on the window. Lowered between the spines and held 3 mm off the window
          until the holes are over the heads, then pressed on to the window.
  mark    an L 6 x 10 mm cut 1.0 mm into the laser-side face (the recessed one) above the slit pocket, reading correctly seen from the laser side: it shows which side faces the laser.
  handle  a tab 20 mm wide on the top edge, up to Y = +52, to hold it by (outside the housings), with a 8 mm hole for a lanyard.

Use: the flush (slit) side faces the camera and the recessed side faces the laser, at both windows: the target is NOT rotated when it is moved from one window to the other. The camera window's
outside face is the sensor-side plane of the sample volume, so with the flush side on that window the fitted distance is the offset. The pitch of a printed target is hard to measure at home, so
the Offset page takes TWO positions with the 50 mm spine fitted and the volume in air (collimation done first): on the camera window (distance o) and on the laser window, where the recessed side
rests on the window and the membrane is one plate thickness in front of it (o + 50 - 3.0 mm), and fits both patterns together for o, as the Collimate page does for the fibre.

Print with the slit face (Z = 0) on the bed, in black or dark grey filament (the membrane must be opaque to the laser at 0.8 mm; the first target was printed so). The slits
print as 0.6 mm gaps: the printed pitch is not exactly the design's 2.0 mm, and the two-position fit finds it.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD offset_target.py
Writes offset_target.FCStd and ../../exports/stl/test-jigs/offset_target.stl (print copy in print/), and prints the fit checks against housing_spacer.py's spines, windows and screw heads.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))
SPACER = os.path.normpath(os.path.join(HERE, "..", "housing-spacer", "housing_spacer.py"))

# what it fits: housing_spacer.py's constants and functions (its main() is not run)
_src = open(SPACER).read().rsplit("\nmain()", 1)[0] + "\n"
_hs = {"__name__": "hs"}
exec(compile(_src, "housing_spacer.py", "exec"), _hs)
HEAD_R, HEAD_H, SCREW_RC, X_FLAT = _hs["HEAD_R"], _hs["HEAD_H"], _hs["SCREW_RC"], _hs["X_FLAT"]
screw_angles = _hs["screw_angles"]

# ---- the target --------------------------------------------------------------------------------------------------------------
PLATE_HALF_W = 17.0              # X +-: clear of the spines' tips (|X| 20) and of the heads under them (inner edge at |X| 20.15), with room to slide sideways when the housings are not quite aligned
PLATE_HALF_H = 31.5              # Y +-: material round the head holes at Y +-25.4 (hole radius 3.6, 2.5 mm wall to the edge)
PLATE_T = 3.0
MEM_T = 0.8                      # the membrane carrying the slits, on the face that rests on the window (Z 0 to MEM_T)
WIN_W, WIN_H = 14.0, 10.0        # the pocket in front of the membrane: X and Y, as in the collimation target
SLIT_W, SLIT_PITCH, SLIT_H, SLIT_N = 0.6, 2.0, 8.0, 2      # as in flange_trough.py; vertical slits, pitch across X
HOLE_R = HEAD_R + 1.75           # for the screw heads at the top and bottom of the sample volume
HANDLE_W, HANDLE_TOP = 20.0, 52.0
LANYARD_R, LANYARD_Y = 4.0, 46.0
L_X0, L_X1, L_Y0, L_Y1, L_STROKE, L_DEPTH = -3.0, 3.0, 9.0, 19.0, 1.6, 1.0     # the recessed L on the laser side, above the slit pocket: as seen from the laser side (X to the right, Y up)
CORNER_R = 3.0                   # the plate's corners


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_z(r, x, y, z0, z1):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def rounded(x0, x1, y0, y1, z0, z1, r):
    """A box with its four edges along Z rounded."""
    s = box(x0, x1, y0, y1, z0, z1)
    for x in (x0, x1):
        for y in (y0, y1):
            cut = box(min(x, x - math.copysign(r, x - (x0 + x1) / 2.0)), max(x, x - math.copysign(r, x - (x0 + x1) / 2.0)),
                      min(y, y - math.copysign(r, y - (y0 + y1) / 2.0)), max(y, y - math.copysign(r, y - (y0 + y1) / 2.0)), z0 - 0.1, z1 + 0.1)
            cx, cy = x - math.copysign(r, x - (x0 + x1) / 2.0), y - math.copysign(r, y - (y0 + y1) / 2.0)
            s = s.cut(cut.cut(cyl_z(r, cx, cy, z0 - 0.2, z1 + 0.2)))
    return s


def make_target():
    s = rounded(-PLATE_HALF_W, PLATE_HALF_W, -PLATE_HALF_H, PLATE_HALF_H, 0.0, PLATE_T, CORNER_R)
    s = s.fuse(rounded(-HANDLE_W / 2.0, HANDLE_W / 2.0, PLATE_HALF_H - 1.0, HANDLE_TOP, 0.0, PLATE_T, CORNER_R))
    s = s.cut(cyl_z(LANYARD_R, 0.0, LANYARD_Y, -0.1, PLATE_T + 0.1))
    s = s.cut(box(-WIN_W / 2.0, WIN_W / 2.0, -WIN_H / 2.0, WIN_H / 2.0, MEM_T, PLATE_T + 0.1))
    for i in range(SLIT_N):
        x = (i - (SLIT_N - 1) / 2.0) * SLIT_PITCH
        s = s.cut(box(x - SLIT_W / 2.0, x + SLIT_W / 2.0, -SLIT_H / 2.0, SLIT_H / 2.0, -0.1, MEM_T + 0.1))
    zt = PLATE_T - L_DEPTH                                                   # the L: a stem and a foot cut into the laser-side face (the one with the pocket), so that the sides cannot be mixed up
    s = s.cut(box(L_X0, L_X0 + L_STROKE, L_Y0, L_Y1, zt, PLATE_T + 0.1)).cut(box(L_X0, L_X1, L_Y0, L_Y0 + L_STROKE, zt, PLATE_T + 0.1))
    for sy in (1, -1):
        s = s.cut(cyl_z(HOLE_R, 0.0, sy * SCREW_RC, -0.1, PLATE_T + 0.1))
    return s.removeSplitter()


def main():
    t = make_target()
    assert t.isValid() and len(t.Solids) == 1 and t.Volume > 0
    bb = t.BoundBox
    print("offset target: valid, volume %.0f mm3, size X %.1f, Y %.1f (%.1f to %.1f), Z %.1f" % (t.Volume, bb.XLength, bb.YLength, bb.YMin, bb.YMax, bb.ZLength))
    # fit checks, in the frame of the assembled instrument: the plate on the left window (Z 0 to PLATE_T)
    left = _hs["housing_envelope"](0)                       # flange, window, tube and the six screw heads
    spine = _hs["make_spine"]()
    spine2 = spine.copy()
    spine2.rotate(V(0, 0, _hs["GAP"] / 2.0), V(0, 1, 0), 180.0)
    for name, other in (("housing (window, tube, heads)", left), ("spine +X", spine), ("spine -X", spine2)):
        common = t.common(other).Volume
        print("  overlap with the %s: %.4f mm3, closest %.2f mm" % (name, common, t.distToShape(other)[0]))
        assert common < 1e-3, name
    heads = [Part.makeCylinder(HEAD_R, HEAD_H, V(SCREW_RC * math.cos(a), SCREW_RC * math.sin(a), 0.0), V(0, 0, 1)) for a in screw_angles()]
    for a, h in zip(screw_angles(), heads):
        d = t.distToShape(h)[0]
        print("  screw head at %4.0f deg: clear of the plate by %.2f mm" % (math.degrees(a), d))
        assert d > 0.5
    for i in range(SLIT_N):
        print("  slit %d: %.2f mm wide, centre X %+.2f mm" % (i, SLIT_W, (i - (SLIT_N - 1) / 2.0) * SLIT_PITCH))
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("offset_target")
    obj = doc.addObject("Part::Feature", "offset_target")
    obj.Shape = t
    Mesh.export([obj], os.path.join(OUT_STL, "offset_target.stl"))
    path = os.path.join(OUT_STL, "print", "offset_target_print.stl")       # the slit face is already on the bed (Z = 0); centred on the origin
    sh = t.copy()
    b = sh.BoundBox
    sh.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    po = doc.addObject("Part::Feature", "offset_target_print")
    po.Shape = sh
    Mesh.export([po], path)
    m = Mesh.Mesh(path)
    print("print copy %.1f x %.1f x %.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "offset_target.FCStd"))


main()
