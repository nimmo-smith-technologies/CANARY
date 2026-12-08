# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Window cap: a round disc that sits on the heads of the window's six screws and has four snap tabs that clip into the recesses in the flange's collar. It protects a housing's window while the
spines are off (transport, storage). The same cap fits both housings (the right one is the left turned about the vertical). It is not a seal.

Frame: housing_spacer.py's. Z is the housing's axis, 0 at the window's outer face and +Z away from the housing; the flange's face is at Z = -6.35, the collar runs back to Z = -14.25.

The recesses (read from the vendor CAD, BR-102922-998 Rev 5, by slicing the collar; vendor Z minus 27.95 gives this frame's Z): four notches in the collar's rim at 45, 135, 225 and 315 degrees from the lugs'
axis, each 26 degrees wide, floor at r 26.2 (the collar is r 29.2 there), from the collar's rear step to Z = -9.95, which leaves a closed rim 3.6 mm deep at the flange's face. Behind Z = -12.35 the
collar is turned down to r 26.0 all round (but for a key at the top). The notches are therefore pockets behind the front rim, open to the rear.

TAB   a strip (width 19 degrees of arc, 1.6 thick) from the disc's edge back along the window's edge and the rim, outside r 29.5 (0.3 clear of the rim), ending in a BARB inside the notch. The barb's
      front face (towards the window) is tilted 40 degrees from the radial plane and clears the rim's rear face by PLAY at the rim's edge, so a pull on the cap pushes the tabs out and it comes off;
      the barb's rear face is a 36 degree lead-in, so the cap snaps on when pressed. The disc's inner face rests on the screw heads, which locates it axially (PLAY of axial movement).
DISC  r 31.1 (flush with the tabs' outside), 2.0 thick, on the heads (2.5 above the window's face: the nominal head envelope of housing_spacer.py, which fits the printed cap).

Print: disc down, tabs up; the barbs' front faces overhang at 50 degrees from the vertical, so use support under them (or a brim of support only on the barbs). PETG or CF-PETG (the tabs flex about 1.2 mm,
about 1.6 % strain at their root); not tested.

Run:  flatpak run --filesystem=<repo> --env=CAP_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD window_cap.py
Writes window_cap.FCStd (the cap, the flange and window envelope and the notches) and window_cap.stl (in place) and the print orientation, into ../../exports/stl/window-cap/ (print/ for the print copy), and prints the fit checks.
"""
import math
import os

import FreeCAD
import Mesh
import MeshPart
import Part

V = FreeCAD.Vector
HERE = os.environ.get("CAP_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "window-cap"))
SPACER = os.path.normpath(os.path.join(HERE, "..", "housing-spacer", "housing_spacer.py"))

# what the cap fits: housing_spacer.py's window, heads and flange (its functions are used, its main() is not run)
_src = open(SPACER).read().rsplit("\nmain()", 1)[0] + "\n"
_hs = {"__name__": "hs"}
exec(compile(_src, "housing_spacer.py", "exec"), _hs)
HEAD_H = _hs["HEAD_H"]
WIN_R, COLLAR_REAR, LUG_FRONT = _hs["WIN_R"], _hs["COLLAR_REAR"], _hs["LUG_FRONT"]
cyl, envelope = _hs["cyl"], _hs["housing_envelope"]

# the collar's recesses (vendor CAD, see above), in this frame
RIM_R = 29.2                            # the collar's radius at the rim and between the notches
NOTCH_R = 26.2                          # the notches' floor
NOTCH_HALF_DEG = 13.0                   # half of a notch's width, about its centre at 45 + 90 k degrees
NOTCH_Z0, NOTCH_Z1 = -12.35, -9.95      # the notch's rear and its front (the rim's rear face)
STEP_R = 26.0                           # the collar behind NOTCH_Z0, all round

# the cap
RT = 29.5                               # the tabs' inner radius: 0.3 clear of the rim, 0.5 of the window's edge
TAB_T = 1.6
RO = RT + TAB_T                         # the disc's and the tabs' outer radius
TAB_HALF_DEG = 9.5                      # half of a tab's width, about 45 + 90 k degrees
DISC_T = 2.0
Z_DISC = HEAD_H                         # the disc's inner face rests on the screw heads
Z_TIP = -12.9                           # the tabs' free end (the collar's rear is at -14.25)
BARB_H = 1.2                            # how far the barb reaches in from the tabs' inner face (the notch's floor is 3.3 from it)
PLAY = 0.3                              # axial clearance between the barb's face and the rim's rear face at the rim's edge
FACE_DEG = 40.0                         # the barb's front face from the radial plane
LEAD_AXIAL = 1.5                        # the lead-in's length along the axis
TIP_FLAT = 0.4                          # the barb's flat top, along the axis


def barb_profile():
    """(r, z) of the barb, a polygon on the tabs' inner face."""
    r_tip = RT - BARB_H
    z_edge = NOTCH_Z1 - PLAY                                      # the front face passes here at the rim's edge (r RIM_R)
    z_face_tip = z_edge - (RIM_R - r_tip) * math.tan(math.radians(FACE_DEG))
    z_face_root = z_edge + (RT - RIM_R) * math.tan(math.radians(FACE_DEG))
    z_c = z_face_tip - TIP_FLAT
    return [(RT, z_face_root), (r_tip, z_face_tip), (r_tip, z_c), (RT - 0.1, Z_TIP), (RT, Z_TIP)]


def revolved(pts, a0, a1):
    """The polygon (r, z) in the XZ plane turned about Z from a0 to a1 degrees."""
    face = Part.Face(Part.makePolygon([V(r, 0, z) for r, z in pts] + [V(pts[0][0], 0, pts[0][1])]))
    s = face.revolve(V(0, 0, 0), V(0, 0, 1), a1 - a0)
    s.rotate(V(0, 0, 0), V(0, 0, 1), a0)
    return s


def make_cap():
    cap = cyl(RO, Z_DISC, Z_DISC + DISC_T)
    tab_pts = [(RT, Z_TIP), (RO, Z_TIP), (RO, Z_DISC + 0.5), (RT, Z_DISC + 0.5)]
    for k in range(4):
        c = 45.0 + 90.0 * k
        tab = revolved(tab_pts, c - TAB_HALF_DEG, c + TAB_HALF_DEG).fuse(revolved(barb_profile(), c - TAB_HALF_DEG, c + TAB_HALF_DEG))
        cap = cap.fuse(tab)
    cap = cap.removeSplitter()
    for r in (0.6, 0.4):                                          # break the disc's outer face edge
        try:
            edges = [e for e in cap.Edges if len(e.Vertexes) == 1 and abs(e.BoundBox.ZMin - (Z_DISC + DISC_T)) < 1e-6 and abs(e.BoundBox.XLength - 2 * RO) < 1e-3]
            f = cap.makeFillet(r, edges)
            if f.isValid() and len(f.Solids) == 1:
                return f
        except Exception:
            pass
    return cap


def flange_with_notches():
    """The housing's envelope (window, heads, collar, lugs, tube) with the collar's recesses cut."""
    s = envelope(0)
    cut = cyl(RIM_R + 1.0, COLLAR_REAR, NOTCH_Z0).cut(cyl(STEP_R, COLLAR_REAR - 1.0, NOTCH_Z0 + 1.0))      # the collar turned down behind the notches (the tube is behind COLLAR_REAR)
    for k in range(4):
        c = 45.0 + 90.0 * k
        cut = cut.fuse(revolved([(NOTCH_R, NOTCH_Z0), (RIM_R + 1.0, NOTCH_Z0), (RIM_R + 1.0, NOTCH_Z1), (NOTCH_R, NOTCH_Z1)], c - NOTCH_HALF_DEG, c + NOTCH_HALF_DEG))
    return s.cut(cut)


def vol(a, b):
    return a.common(b).Volume


def main():
    cap = make_cap()
    fl = flange_with_notches()
    bb = cap.BoundBox
    print("cap: valid %s, solids %d, volume %.0f mm3 (%.1f g at 1.3 g/cm3), X %.1f Y %.1f Z %.1f to %.1f" % (cap.isValid(), len(cap.Solids), cap.Volume, cap.Volume * 1.3e-3, bb.XLength, bb.YLength, bb.ZMin, bb.ZMax))
    print("overlap with the housing (window, heads, collar with its recesses, lugs, tube; must be 0): %.3f mm3" % vol(cap, fl))
    print("closest approach to the housing: %.3f mm (0 where the disc rests on the heads)" % cap.distToShape(fl)[0])
    rim = cyl(RIM_R, NOTCH_Z1, LUG_FRONT)
    print("closest approach to the collar's front rim: %.3f mm (the barb's face at the rim's edge, PLAY %.2f)" % (cap.distToShape(rim)[0], PLAY))
    floor = cyl(RT + 0.2, COLLAR_REAR - 2.0, NOTCH_Z1).cut(cyl(NOTCH_R, COLLAR_REAR - 3.0, NOTCH_Z1 + 1.0))
    barb = revolved(barb_profile(), 45.0 - TAB_HALF_DEG, 45.0 + TAB_HALF_DEG)
    print("barb: tip radius %.2f, notch floor %.2f (%.2f clear), barb at %.2f to %.2f mm in Z, notch at %.2f to %.2f" % (RT - BARB_H, NOTCH_R, RT - BARB_H - NOTCH_R, barb.BoundBox.ZMin, barb.BoundBox.ZMax, NOTCH_Z0, NOTCH_Z1))
    side = (NOTCH_HALF_DEG - TAB_HALF_DEG) * math.pi / 180.0 * (RT - BARB_H)
    free = Z_DISC - (barb_profile()[2][1])
    defl = RIM_R - (RT - BARB_H) + 0.3
    eps = 3.0 * TAB_T * defl / (2.0 * free * free)
    w = 2.0 * RT * math.sin(math.radians(TAB_HALF_DEG))
    k = 2100.0 * w * TAB_T ** 3 / (4.0 * free ** 3)
    print("tabs: %.1f wide, %.1f free length, clear of the notch's sides by %.1f mm at the barb; to pass the rim each flexes %.1f mm: strain about %.1f %% at the root, force about %.1f N each (PETG, E 2100 MPa), %.0f N for four, pull-off about %.0f N, push-on about %.0f N (rough)" % (
        w, free, side, defl, 100.0 * eps, k * defl, 4.0 * k * defl, 4.0 * k * defl / math.tan(math.radians(FACE_DEG)), 4.0 * k * defl / math.tan(math.radians(36.0))))
    os.makedirs(OUT_STL, exist_ok=True)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("window_cap")
    for name, sh in (("cap", cap), ("housing_end", fl)):
        doc.addObject("Part::Feature", name).Shape = sh
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "window_cap.FCStd"))
    pr = cap.copy()
    pr.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)                      # disc down, tabs up
    pr.translate(V(0, 0, -pr.BoundBox.ZMin))
    for fn, shape in ((os.path.join(OUT_STL, "window_cap.stl"), cap), (os.path.join(OUT_STL, "print", "window_cap_print.stl"), pr)):
        m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False)
        m.write(fn)


main()
