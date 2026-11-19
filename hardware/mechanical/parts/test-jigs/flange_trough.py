# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Collimation-check jig for the housing mounts (issues #5 and #21): a trough, in the style of the charging dock's cradle, that holds the camera and laser flanges (BR-102922-998,
without their acrylic tubes or windows, but with the camera cage and the collimator mounted) coaxial and facing each other, with a row of grooves at a regular pitch; and slit targets
that stand in the same grooves between the flanges.

All dimensions in mm, built by FreeCAD 1.1.4 in headless mode. X is the optical axis (light travels towards +X: the laser flange at small X, the camera flange at large X),
Y is horizontal, Z is up and the optical axis is at Y = Z = 0. The flanges stand with their key up, so that their lugs (reach 31.75, 14.2 mm wide, 6.0 mm thick, on the window
side of the collar) are horizontal, along Y.

Two printed parts:

  trough   a block whose floor is a half-round LAND of r 25.7, under the flanges' inserts (r 25.5 where they are largest: the tube-side body with the O-ring grooves, which therefore
           carries the weight of the units behind the flanges), crossed by GROOVES at a regular pitch: each groove is a full semicircle of r 29.2, 8.2 mm wide, for the flange's 58 mm
           collar (7.9 mm long, with its chamfered rear edge), with the slot for the lugs (to r 32.25, down to 8.6 mm below the axis) at its sides. The walls end at the flanges' mid-height. A flange is lowered in from above with its face (the window's
           plane) against the groove's front wall; a laser flange has its face at the groove's +X side and a camera flange at its -X side, so the same grooves serve both. The
           windows are not mounted in the jig, but the grooves are spaced as if they were (each 6.35 mm thick, outside the flange face): with the camera flange 3 grooves on from
           the laser flange, the windows' outer faces would be exactly 50 mm apart (the instrument's path length). The pitch is 23.53 mm, so each further groove adds that.
           The pitch is long so that the land between grooves (15.3 mm) is as long as the flange's tube-side body (13.6 mm): that body's three ribs (r 25.5, at 0.2 to 1.8, 4.1 to 5.8 and 8.1 to
           10.3 mm from the inner face, with the O-ring grooves between them) then all rest on the land; at a pitch of 10 mm the lands fell between the ribs and carried none of them.
           Each spacing between two main grooves also has two narrow TARGET grooves (2.8 mm wide, 1.5 mm from the main groove), one beside each: 'A' beside the one at the laser
           side and 'B' beside the one at the camera side, so that a target can stand close to either flange (about 6 mm from its face) or a pitch further in. They are the same
           profile as the main grooves, and cut into the lands (the ribs' support with them is printed). The main grooves are numbered (raised 0.6 mm) on the wall's top, the target grooves 0A, 0B, 1A ...
           (the number of the spacing: the one after main groove 0 is 0, and so on). Print with the base down.
  target   a thin disc (2.5 mm) standing in a target groove, with lugs like the flanges', carries the slit membrane (two 0.6 mm slits 2.0 mm apart) on its rear face (the one
           towards the laser): put it in any target groove between the flanges; the groove's label gives its distance from the sensor (table printed). Print with its rear face on the bed.

Hardware: none. The flanges drop in; the laser unit (collimator_v1) and the camera cage stay in them.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD flange_trough.py
Writes flange_trough.FCStd (parts and a view document with the flanges in place) and one STL per part into ../../exports/stl/test-jigs/ (print copies in print/).
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))
FLANGE_FILE = os.path.normpath(os.path.join(HERE, "..", "..", "vendor", "blue-robotics", "BR-102922-998_Rev_5.FCStd"))

# ---- the flange (read from the vendor CAD) ----------------------------------------------------------------------------------
COLLAR_R, COLLAR_LEN = 29.0, 7.9     # the 58 mm collar (z 13.6 to 21.5: its rear edge is chamfered from r 25.1 at 13.6 to r 29 at 14.0)
INSERT_R = 25.47                     # the tube-side body's largest radius (z 0 to 14), with the O-ring grooves cut into it
LUG_R, LUG_T, LUG_HALF_H = 31.75, 6.0, 7.1       # the two horizontal lugs: reach, thickness (z 15.5 to 21.5) and half-height (14.2 mm wide)
WINDOW_FACE_Z, WINDOW_T = 21.5, 6.35             # the window is not in the jig, but the grooves are spaced as if it were: it stands on the face z = 21.5
SENSOR_Z = 15.0                                  # the camera's sensor surface (camera cage)

# ---- the jig ----------------------------------------------------------------------------------------------------------------
FIT = 0.2                         # radial clearance of the collar and the insert
GROOVE_R = COLLAR_R + FIT
LAND_R = INSERT_R + FIT
GROOVE_W = COLLAR_LEN + 0.3
SLOT_BELOW = LUG_HALF_H + 1.5     # the lug slots' floors are this far below the axis (the fillets where the lugs meet the collar reach 8.1 mm below it)
SLOT_OUT = LUG_R + 0.5            # to this distance from the axis
WALL = 4.0                        # solid wall outside the slots
BASE_T = 4.0                      # under the grooves
TOP_Z = 0.0                       # top of the walls: the flanges' mid-height (the axis); the lugs, 14.2 mm tall, stand half in their slots, which still hold them axially
SEP_STEPS = 3                      # grooves between the laser and the camera flange at the instrument's 50 mm
D_NOMINAL = 50.0
# mid-planes of the grooves for the windows' outer faces D apart: a laser flange's face is half the collar (3.95 mm) beyond its groove's mid-plane, a camera flange's that short of
# its own, and each window stands 6.35 mm outside its face: mid-plane distance = D + 2 x 6.35 + the collar's length
GROOVE_SPAN = D_NOMINAL + 2.0 * WINDOW_T + COLLAR_LEN
PITCH = GROOVE_SPAN / SEP_STEPS
N_GROOVES = 8
MARGIN = 16.0                     # trough beyond the first and last groove's mid-plane
WIDTH = 2.0 * (SLOT_OUT + WALL)
Z_BOTTOM = -(GROOVE_R + BASE_T)

# target
TGT_T = 2.5                       # thin, so that it fits a narrow groove close to a flange
TG_W = TGT_T + 0.3                # target groove width
TG_WALL = 1.5                     # wall between a main groove and the target groove beside it
TGT_MEM_T = 0.8
TGT_WIN_W, TGT_WIN_H = 14.0, 10.0
SLIT_W, SLIT_PITCH, SLIT_H, SLIT_N = 0.6, 2.0, 8.0, 2      # two slits: one pitch, measured at every distance
TGT_R = COLLAR_R

GROOVE_X = [MARGIN + k * PITCH for k in range(N_GROOVES)]
X_END = GROOVE_X[-1] + MARGIN
# two target grooves in each spacing between main grooves: A beside the main groove at the laser side (lower number), B beside the one at the camera side
TARGETS = []
for k in range(N_GROOVES - 1):
    TARGETS.append(("%dA" % k, GROOVE_X[k] + GROOVE_W / 2.0 + TG_WALL + TG_W / 2.0))
    TARGETS.append(("%dB" % k, GROOVE_X[k + 1] - GROOVE_W / 2.0 - TG_WALL - TG_W / 2.0))
LABEL_H = 0.6                     # height of the embossed numbers and labels
RIBS = [(0.15, 1.75), (4.05, 5.75), (8.05, 10.25)]     # the flange body's ribs (r 25.5), as z from its inner face; the O-ring grooves lie between them


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def engrave_numbers(s):
    """The groove numbers (main grooves) and labels (target grooves: 0A, 0B, 1A ... : the spacing's number and A or B) on the top of the wall at -Y, reading along X,
    centred on each groove, embossed LABEL_H high (skipped if no font is found)."""
    font = next((f for f in ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(f)), None)
    if not font:
        print("numbers skipped: no font")
        return s
    y_mid = -(SLOT_OUT + WALL / 2.0)
    for label, xc in [(str(k), x) for k, x in enumerate(GROOVE_X)] + TARGETS:
        try:
            wires = Part.makeWireString(label, font, 2.8, 0)
            txt = None
            for group in wires:
                faces = sorted([Part.Face(w) for w in group], key=lambda f: -f.Area)
                glyph = faces[0]
                for hole in faces[1:]:
                    glyph = glyph.cut(hole)
                txt = glyph if txt is None else txt.fuse(glyph)
            bb = txt.BoundBox
            txt.translate(V(xc - (bb.XMin + bb.XMax) / 2.0, y_mid - (bb.YMin + bb.YMax) / 2.0, 0))
            solid = txt.extrude(V(0, 0, LABEL_H + 0.1))
            solid.translate(V(0, 0, TOP_Z - 0.1))
            s = s.fuse(solid)
        except Exception as e:
            print("label %s skipped: %s" % (label, e))
    return s


def make_trough():
    s = box(0.0, X_END, -WIDTH / 2.0, WIDTH / 2.0, Z_BOTTOM, TOP_Z)
    s = s.cut(cyl_x(-0.1, X_END + 0.1, 0.0, 0.0, LAND_R))                                    # the land: a half-round under the inserts ...
    s = s.cut(box(-0.1, X_END + 0.1, -LAND_R, LAND_R, 0.0, TOP_Z + 0.1))                     # ... open above the axis, so that a flange drops in
    for xc in GROOVE_X:                                                                       # the grooves: a full semicircle for the collar, open above, and the slots for the lugs
        x0, x1 = xc - GROOVE_W / 2.0, xc + GROOVE_W / 2.0
        g = cyl_x(x0, x1, 0.0, 0.0, GROOVE_R).fuse(box(x0, x1, -GROOVE_R, GROOVE_R, 0.0, TOP_Z + 0.1))
        g = g.fuse(box(x0, x1, -SLOT_OUT, SLOT_OUT, -SLOT_BELOW, TOP_Z + 0.1))
        s = s.cut(g)
    for name, xc in TARGETS:                                                                  # the narrow grooves for the target, the same profile
        x0, x1 = xc - TG_W / 2.0, xc + TG_W / 2.0
        g = cyl_x(x0, x1, 0.0, 0.0, GROOVE_R).fuse(box(x0, x1, -GROOVE_R, GROOVE_R, 0.0, TOP_Z + 0.1))
        g = g.fuse(box(x0, x1, -SLOT_OUT, SLOT_OUT, -SLOT_BELOW, TOP_Z + 0.1))
        s = s.cut(g)
    return engrave_numbers(s)


def make_target():
    """Built with its groove's mid-plane at x = 0: a disc of r TGT_R and the lugs, TGT_T thick, a pocket in the front (towards the camera) leaving the membrane at the rear."""
    t = TGT_T / 2.0
    s = cyl_x(-t, t, 0.0, 0.0, TGT_R)
    s = s.fuse(box(-t, t, TGT_R - 3.0, LUG_R, -LUG_HALF_H, LUG_HALF_H)).fuse(box(-t, t, -LUG_R, -(TGT_R - 3.0), -LUG_HALF_H, LUG_HALF_H))
    s = s.cut(box(-t + TGT_MEM_T, t + 0.1, -TGT_WIN_W / 2.0, TGT_WIN_W / 2.0, -TGT_WIN_H / 2.0, TGT_WIN_H / 2.0))
    for i in range(SLIT_N):
        y = (i - (SLIT_N - 1) / 2.0) * SLIT_PITCH
        s = s.cut(box(-t - 0.1, -t + TGT_MEM_T + 0.1, y - SLIT_W / 2.0, y + SLIT_W / 2.0, -SLIT_H / 2.0, SLIT_H / 2.0))
    return s


def load_flange():
    """The vendor CAD turned into the jig's frame: (x, y, z) -> (X, Y, Z) = (z, x, y), with X = 0 at the flange's inner face."""
    doc = FreeCAD.openDocument(FLANGE_FILE)
    shape = [o for o in doc.Objects if o.TypeId == "Part::Feature"][0].Shape.copy()
    FreeCAD.closeDocument(doc.Name)
    shape.transformShape(FreeCAD.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1))
    return shape


def face_x(kind, groove):
    """x of the flange's window face (z = 21.5) in the groove: a laser flange's at the groove's +X side (window towards +X), a camera flange's at its -X side."""
    xc = GROOVE_X[groove]
    return xc + COLLAR_LEN / 2.0 if kind == "laser" else xc - COLLAR_LEN / 2.0


def placed(flange, kind, groove):
    f = flange.copy()
    if kind == "laser":
        f.translate(V(face_x(kind, groove) - WINDOW_FACE_Z, 0, 0))
    else:
        f.rotate(V(0, 0, 0), V(0, 0, 1), 180.0)
        f.translate(V(face_x(kind, groove) + WINDOW_FACE_Z, 0, 0))
    return f


def main():
    trough, target = make_trough(), make_target()
    parts = {"trough": trough, "target": target}
    doc = FreeCAD.newDocument("flange_trough")
    os.makedirs(OUT_STL, exist_ok=True)
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-7s volume %8.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "flange_trough_%s.stl" % name))
    doc.recompute()
    # print copies: the trough as it is with its base down; the target with its rear face down (rotate -90 about Y: the rear, at -X, goes to the bed)
    for name, rot in (("trough", None), ("target", -90.0)):
        sh = parts[name].copy()
        if rot:
            sh.rotate(V(0, 0, 0), V(0, 1, 0), rot)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "flange_trough_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-7s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "flange_trough.FCStd"))
    pt = doc.getObject("target_print").Shape
    print("target as printed: %d wires in a slice at 0.4 mm (the outline and the %d slits: the slit membrane is on the bed), %d at 2 mm (the outline and the pocket)" % (
        len(pt.slice(V(0, 0, 1), 0.4)), SLIT_N, len(pt.slice(V(0, 0, 1), 2.0))))

    print("\npitch %.4f mm (%d steps = %.2f = %.1f + 2 x %.2f + %.1f), %d grooves of %.1f mm, length %.1f mm, width %.1f, height %.1f" % (
        PITCH, SEP_STEPS, GROOVE_SPAN, D_NOMINAL, WINDOW_T, COLLAR_LEN, N_GROOVES, GROOVE_W, X_END, WIDTH, TOP_Z - Z_BOTTOM))
    print("wall between grooves: %.2f mm" % (PITCH - GROOVE_W))

    flange = load_flange()
    for a in (SEP_STEPS, N_GROOVES - 1):
        fl, fc = placed(flange, "laser", 0), placed(flange, "camera", a)
        d = (face_x("camera", a) - WINDOW_T) - (face_x("laser", 0) + WINDOW_T)
        print("flanges in grooves 0 and %d: the windows' outer faces would be %.2f mm apart; overlap with the trough: laser flange %.3f, camera flange %.3f mm3; closest %.2f / %.2f mm" % (
            a, d, trough.common(fl).Volume, trough.common(fc).Volume, trough.distToShape(fl)[0], trough.distToShape(fc)[0]))
    cuts = [(x - GROOVE_W / 2.0, x + GROOVE_W / 2.0) for x in GROOVE_X] + [(x - TG_W / 2.0, x + TG_W / 2.0) for n, x in TARGETS]

    def rib_on_land(kind, g):
        """Length (mm) of the flange body's ribs that rest on the land (not over a groove) with the flange's collar in main groove g."""
        fx, tot = face_x(kind, g), 0.0
        for z0, z1 in RIBS:
            a, b = (fx - WINDOW_FACE_Z + z0, fx - WINDOW_FACE_Z + z1) if kind == "laser" else (fx + WINDOW_FACE_Z - z1, fx + WINDOW_FACE_Z - z0)
            free = b - a - sum(max(0.0, min(b, c1) - max(a, c0)) for c0, c1 in cuts)
            tot += max(free, 0.0)
        return tot
    full = sum(z1 - z0 for z0, z1 in RIBS)
    print("ribs resting on the land (mm of %.1f), with the target grooves cut: laser flange in groove 0 %.1f, in 1 %.1f, in 2 %.1f; camera flange in groove 3 %.1f, 4 %.1f, 5 %.1f, 6 %.1f, 7 %.1f" % (
        full, rib_on_land("laser", 0), rib_on_land("laser", 1), rib_on_land("laser", 2),
        rib_on_land("camera", 3), rib_on_land("camera", 4), rib_on_land("camera", 5), rib_on_land("camera", 6), rib_on_land("camera", 7)))
    print("target grooves: %.1f mm wide, %.1f mm from the main groove; the target's membrane in groove kA is %.1f mm beyond the laser flange's face when the flange is in groove k" % (
        TG_W, TG_WALL, TARGETS[0][1] - TGT_T / 2.0 + TGT_MEM_T / 2.0 - face_x("laser", 0)))
    print("\ndistance from the camera sensor surface to the target's membrane mid-plane (mm), the laser flange in groove 0 and the camera flange in groove A; "
          "'-' = the target would meet a flange:")
    for a in range(SEP_STEPS, N_GROOVES):
        x_sensor = face_x("camera", a) + (WINDOW_FACE_Z - SENSOR_Z)
        fl, fc = placed(flange, "laser", 0), placed(flange, "camera", a)
        row = []
        for name, xc in TARGETS[:2 * a]:
            tgt = target.copy()
            tgt.translate(V(xc, 0, 0))
            clash = tgt.common(fl).Volume + tgt.common(fc).Volume > 1e-6
            row.append("%s:%s" % (name, "-" if clash else "%.1f" % (x_sensor - (xc - TGT_T / 2.0 + TGT_MEM_T / 2.0))))
        d = (face_x("camera", a) - WINDOW_T) - (face_x("laser", 0) + WINDOW_T)
        print("  camera flange in groove %d (windows %5.1f mm apart): %s" % (a, d, "  ".join(row)))

    view = FreeCAD.newDocument("flange_trough_view")
    for name, shape in (("trough", trough), ("laser_flange_vendor_geometry", placed(flange, "laser", 0)), ("camera_flange_vendor_geometry", placed(flange, "camera", SEP_STEPS))):
        o = view.addObject("Part::Feature", name)
        o.Shape = shape
    for name, xc in TARGETS:
        if not name.startswith(("0", "1", "2")):
            continue
        t = target.copy()
        t.translate(V(xc, 0, 0))
        o = view.addObject("Part::Feature", "target_groove_%s" % name)
        o.Shape = t
    view.recompute()
    view.saveAs(os.path.join(HERE, "flange_trough_view.FCStd"))


main()
