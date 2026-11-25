# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Collimator version 1 (issues #5 and #21): the laser side's mount for the window flange (BR-102922-998). The lens cell of version 0 without its rail block and
clamp lugs, with a ring behind it that bolts to the flange's four M3 holes; the cell stands in the flange's bore with the lens apex 1 mm behind the window.
The connector's collar is the version 0 part (collimator_v0.py, no longer in the repository) with its lugs turned to the new screw angles. The tube is the version 0 tube regenerated (see below).

The frame is the flange's, turned so that the optical axis is X: the flange's (x, y, z) are here (Y, Z, X). X = 0 is the flange's inner (tube side) face, the window's
rear face is at X = 21.5, and the flange's M3 holes are at (Y, Z) = (+-15.2, +-15.2). The axis is at Y = Z = 0. Angles are from +Y towards +Z, so the tube's
two clamp lugs (0 and 180 degrees) lie along the flange's horizontal axis (the flange's own lugs are on the diagonals, the key is up) and the focus screws
(110, 230, 350 degrees: version 0's pattern turned 20 degrees clockwise seen from behind) lift the +Y side's lower screw away from the laser driver board's capacitor (5.25 mm tall); the -Y side's gets nearer
the board, which has no components there. The collar's lugs follow (its connector seat does not turn).

Three printed parts (the collar as version 0):

  cell    ring X -4.4 to 0 (radius 23.8) against the flange's inner face, four M3 clearance holes on the flange's holes and two hexagonal recesses for the
          tube's clamp nuts, open to the front (the nut is loaded from the front, before the cell goes into the flange, and cannot fall out once the screw is in it);
          big windows through the ring let air through (a large one at the top and bottom, a small one in each of the other four gaps).
          Core X 0 to 19.3 (radius 15.5, 3.5 mm inside the flange's lugs), lens pocket from the rear, a single 45 degree cone from the pocket to the aperture (the lens rests with its rim on it), the lens apex at
          X = 20.5, 1.0 mm from the window. Print with the ring's rear face down: the cone is the only overhang and needs no support.
  tube    as version 0 with: the spigot 5.5 mm longer (the ring takes 4.4 mm of the cell's length and the clamp lugs stand 1.5 mm off it); the clamp screws at
          radius 18.75 instead of 17.05, so that the nuts sit outside the core (loaded from the front) rather than in slots; two vent holes of 3.5 mm
          through the front lugs' plate (top and bottom) so that the air between the fibre and the lens is open to the housing. Print rear face down.
  collar  collimator_v0.py's collar with its three lugs at the new screw angles (collimator_v1_collar.stl; the connector seat and everything else as version 0).

The unit (lens in the cell, tube clamped to the cell with the nuts in the ring, collar and connector on) goes into the flange from behind and is held by 4 x M3 x 8
screws from the rear of the ring. No turning is needed: nothing in front of the ring reaches beyond radius 15.5.

Run:  flatpak run --filesystem=<repo> --env=COLL_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD collimator_v1.py
Writes collimator_v1.FCStd and one STL per part into ../../exports/stl/collimator/ (print copies in print/), and prints the checks against the flange CAD.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("COLL_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "collimator"))
FLANGE_FILE = os.path.normpath(os.path.join(HERE, "..", "..", "vendor", "blue-robotics", "BR-102922-998_Rev_5.FCStd"))

Z_AX = 0.0                          # (the optical axis is the X axis)
WINDOW_X = 21.5                     # the window's rear face
APEX_GAP = 1.0                      # lens apex to the window
LUG_HOLE = 15.2                     # the flange's M3 holes are at (+-LUG_HOLE, +-LUG_HOLE)
TUBE_ID = 50.8                      # the acrylic tube (2 inch series)

# ---- M3 hardware and the version 0 numbers (copied from collimator_v0.py) ----------------------------------------------------
M3_CLEAR, M3_NUT_AF, M3_NUT_T = 3.6, 5.8, 2.6
NUT_POCKET_CLEAR = 0.10
NUT_RC = (M3_NUT_AF + NUT_POCKET_CLEAR) / math.sqrt(3.0)
LUG_W = 2.0 * NUT_RC + 4.2
LUG_OUT = 3.9
LUG_R_OUT, LUG_R_IN = 2.0, 2.5
HEAD_D, HEAD_H = 5.7, 1.7
CB_D, CB_DEPTH = 6.4, 2.2
NUT_WALL = 1.6
NUT_SLOT_T = M3_NUT_T + 0.1          # the nut's slot in the tube's lug: 0.1 mm of end play (was 0.2)

LENS = dict(od=25.38, tc=11.4, te=7.65)
FIBRE_TO_FLAT = 38.9
BORE_D = 25.8
SPIG_R = (BORE_D - 0.2) / 2.0
CELL_R = 15.5
A_R = 10.6                        # the aperture's radius (version 0's funnel: 11.8 - 1.2)
FRONT_LAND = 0.5                  # the aperture's cylindrical land in front of the cone
CLAMP_ANGLES = (0.0, 180.0)
T_FL = 5.0
G_CLAMP = 1.5

SUPPORT_LEN = 4.0
NOSE_D, NOSE_LEN, BODY_D = 5.8, 3.8, 6.8
KEY_W, KEY_LEN, KEY_TOP_R = 2.0, 2.0, 3.4
FIT = 0.20
T_COL = 6.0
SEAT_DEPTH = 2.0
FERRULE_PROTRUDE = SUPPORT_LEN - (T_COL - SEAT_DEPTH - NOSE_LEN)
TILT_DEG = 3.7

TUBE_R = 12.0
TUBE_BORE_D = 18.3
SLIDE_CLEAR = 0.15
SPIGOT_D, SPIGOT_BORE_D, SPIGOT_L = TUBE_BORE_D - SLIDE_CLEAR, 14.0, 20.0
FLANGE_L = 9.0
COLLAR_R = 11.5
ADJ_R = TUBE_BORE_D / 2.0 + 1.2 + (M3_NUT_AF + NUT_POCKET_CLEAR) / 2.0
ADJ_ANGLES = (110.0, 230.0, 350.0)   # the focus screws: version 0's (90, 210, 330) turned 20 degrees clockwise seen from behind (increasing angle), so that the lower screw on the +Y side lifts away from the laser driver board's components (its 5.25 mm capacitor)
G_NOM, G_RANGE = 2.0, 1.5
COLKEY_ANGLE, COLKEY_W, COLKEY_H = 50.0, 2.0, 0.8     # the collar's key: a rib along the spigot (between the screws at 350 and 110 degrees) that slides in a groove in the tube's bore, so that the collar cannot turn
COLKEY_GROOVE_W, COLKEY_GROOVE_D = 2.2, 1.0           # the groove: 0.1 mm of play each side across, 0.2 mm radially
ROOF_T, POCKET_H, THROAT_W, POCKET_W = 1.2, 2.0, 3.5, 5.7   # the focus screws' head pockets (side-loading): the head (cushion, 5.3 across, 2.0 at its edge, 2.3 at the crown) is 2.0 mm thick at its edge; the pocket is 2.0 deep (no clearance), 0.4 wider than the head
CRUSH_H, CRUSH_W = 0.15, 0.5            # two crush ribs on each pocket's front shoulder (beside the throat) that the head's flat underside squeezes flat, so that the head is gripped whatever the printing's tolerance

# ---- version 1 ----------------------------------------------------------------------------------------------------------------
RING_T = 4.4                        # ring thickness: the nut recess (2.8) and 1.6 mm of floor
RING_R = 23.8                       # as the camera cage's ring (inside the 25.4 mm radius of the tube)
CLAMP_R = CELL_R + 0.3 + (M3_NUT_AF + NUT_POCKET_CLEAR) / 2.0     # the clamp nuts' inner flat 0.3 mm outside the core (18.75): loaded from the front
VENT_R0, VENT_R1 = 16.8, 22.3       # radial extent of the ring's windows (1.3 mm of core wall inside, 1.5 mm of rim outside)
WINDOWS = ((15.5, 36.0), (54.0, 126.0), (144.0, 164.5), (195.5, 216.0), (234.0, 306.0), (324.0, 344.5))   # degrees; between the nut recesses and the M3 holes
VENT_D = 3.5                        # the tube's vent holes
SCREW_HEAD_AT_RING = HEAD_H         # M3 x 8 truss screws from the rear of the ring


def lens_geometry(p):
    r = p["od"] / 2.0
    s = p["tc"] - p["te"]
    R = (r * r + s * s) / (2.0 * s)
    return R, (lambda rho: p["tc"] - (R - math.sqrt(R * R - rho * rho)))


LENS_R, LENS_T = lens_geometry(LENS)

# positions along the axis (the flange's z)
X_SEAT = WINDOW_X - APEX_GAP - LENS["tc"]                         # the lens's flat face
X_APEX = X_SEAT + LENS["tc"]
LENS_RIM_R = LENS["od"] / 2.0
X_RIM = X_SEAT + LENS["te"]                                       # the lens's rim, where it meets the cone
X_CONE_BORE = X_RIM + (LENS_RIM_R - BORE_D / 2.0)                 # the 45 degree cone runs from the pocket's wall (radius BORE_D/2) ...
X_CONE_AP = X_RIM + (LENS_RIM_R - A_R)                            # ... to the aperture (radius A_R), through the lens's rim
X_FF = X_CONE_AP + FRONT_LAND                                     # front face of the cell
X_CELL_REAR = -RING_T
X_TF = X_CELL_REAR - G_CLAMP
X_TIP = X_SEAT - FIBRE_TO_FLAT
X_PLATE_FRONT = X_TIP - FERRULE_PROTRUDE
X_COL_REAR = X_PLATE_FRONT - T_COL
X_TUBE_REAR = X_PLATE_FRONT + G_NOM

# ---- helpers ----------------------------------------------------------------------------------------------------------------


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_z(z0, z1, x, y, d):
    return Part.makeCylinder(d / 2.0, z1 - z0, V(x, y, z0), V(0, 0, 1))


def revolve_x(pts):
    poly = [V(x, r, 0) for (x, r) in pts]
    poly.append(poly[0])
    return Part.Face(Part.makePolygon(poly)).revolve(V(0, 0, 0), V(1, 0, 0), 360)


def about_axis(shape, angle):
    """Shape built for the position straight above the axis (+Z), turned about the optical axis to the angle (degrees from +Y towards +Z)."""
    shape.rotate(V(0, 0, Z_AX), V(1, 0, 0), angle - 90.0)
    return shape


def at_angle(r, angle):
    return r * math.cos(math.radians(angle)), Z_AX + r * math.sin(math.radians(angle))


def lug(x0, x1, angle, r_in, r_out):
    return about_axis(box(x0, x1, -LUG_W / 2.0, LUG_W / 2.0, Z_AX + r_in, Z_AX + r_out), angle)


def round_edges(shape, x0, x1, core_r):
    def pick(inner):
        out = []
        for e in shape.Edges:
            v0, v1 = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if abs(v1.y - v0.y) < 1e-6 and abs(v1.z - v0.z) < 1e-6 and abs(v1.x - v0.x) > 0.9 * (x1 - x0):
                d = math.hypot(v0.y, v0.z - Z_AX)
                if (d < core_r + 0.3) == inner:
                    out.append(e)
        return out
    for inner, r in ((True, LUG_R_IN), (False, LUG_R_OUT)):
        edges = pick(inner)
        if edges:
            shape = shape.makeFillet(r, edges)
    return shape


def plate(x0, x1, core_r, angles, r_out):
    s = cyl_x(x0, x1, 0, Z_AX, core_r)
    for a in angles:
        s = s.fuse(lug(x0, x1, a, core_r - 3.0, r_out))
    return round_edges(s.removeSplitter(), x0, x1, core_r)


def gusset(x_face, r_in, r_out, angle):
    w = LUG_W - 2.0 * LUG_R_OUT
    pts = [V(x_face, -w / 2.0, Z_AX + r_in), V(x_face, -w / 2.0, Z_AX + r_out), V(x_face + (r_out - r_in), -w / 2.0, Z_AX + r_in)]
    pts.append(pts[0])
    return about_axis(Part.Face(Part.makePolygon(pts)).extrude(V(0, w, 0)), angle)


def hexagon(x0, x1, r_c):
    """Hexagonal prism for an M3 nut with its axis at radius r_c straight above the axis, a flat towards the centreline, X from x0 to x1."""
    pts = [V(x0, NUT_RC * math.cos(math.radians(60 * i)), Z_AX + r_c + NUT_RC * math.sin(math.radians(60 * i))) for i in range(6)]
    pts.append(pts[0])
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def nut_pocket(x0, x1, angle, r_c, r_out):
    """Slot for an M3 nut, open to the outside, for the tube's focus-screw nuts. The slot is one nut across flats wide (plus NUT_POCKET_CLEAR) and the nut sits in it with two flats against the sides, so that the sides stop it turning;
    the slot's inner end is the hexagon's corner (the nut's corner points at the bore)."""
    pts = [V(x0, NUT_RC * math.cos(math.radians(30 + 60 * i)), Z_AX + r_c + NUT_RC * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    pts.append(pts[0])
    hexa = Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))
    w = (M3_NUT_AF + NUT_POCKET_CLEAR) / 2.0
    slot = box(x0, x1, -w, w, Z_AX + r_c, Z_AX + r_out)
    return about_axis(hexa.fuse(slot), angle)


def annular_sector(x0, x1, r0, r1, a0, a1):
    """Sector of an annulus (radii r0, r1; angles a0 to a1 from +Y towards +Z) from X x0 to x1, outlines through arcs."""
    def p(r, a):
        return V(x0, r * math.cos(math.radians(a)), Z_AX + r * math.sin(math.radians(a)))
    am = (a0 + a1) / 2.0
    e = [Part.Arc(p(r1, a0), p(r1, am), p(r1, a1)).toShape(), Part.LineSegment(p(r1, a1), p(r0, a1)).toShape(),
         Part.Arc(p(r0, a1), p(r0, am), p(r0, a0)).toShape(), Part.LineSegment(p(r0, a0), p(r1, a0)).toShape()]
    return Part.Face(Part.Wire(e)).extrude(V(x1 - x0, 0, 0))


def fillet_x_edges(shape, rad, x0, x1):
    """Round the edges parallel to the axis that run the whole of x0..x1."""
    edges = []
    for e in shape.Edges:
        v0, v1 = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(v1.y - v0.y) < 1e-6 and abs(v1.z - v0.z) < 1e-6 and abs(abs(v1.x - v0.x) - (x1 - x0)) < 1e-6:
            edges.append(e)
    try:
        f = shape.makeFillet(rad, edges)
        return f if f.isValid() else shape
    except Exception:
        return shape

# ---- parts ------------------------------------------------------------------------------------------------------------------


def make_cell():
    s = cyl_x(X_CELL_REAR, X_FF, 0, Z_AX, CELL_R).fuse(cyl_x(X_CELL_REAR, 0.0, 0, Z_AX, RING_R))
    vent = None
    for a0, a1 in WINDOWS:
        w = fillet_x_edges(annular_sector(X_CELL_REAR - 0.1, 0.1, VENT_R0, VENT_R1, a0, a1), 1.0, X_CELL_REAR - 0.1, 0.1)
        vent = w if vent is None else vent.fuse(w)
    s = s.cut(vent)
    for sy in (1, -1):                                                                              # M3 clearance holes on the flange's holes
        for sz in (1, -1):
            s = s.cut(cyl_x(X_CELL_REAR - 0.1, 0.1, sy * LUG_HOLE, sz * LUG_HOLE, M3_CLEAR / 2.0))
    s = s.cut(cyl_x(X_CELL_REAR - 0.1, X_CONE_BORE, 0, Z_AX, BORE_D / 2.0))                         # lens pocket, open at the rear
    funnel = revolve_x([(X_CONE_BORE, 0), (X_CONE_BORE, BORE_D / 2.0), (X_CONE_AP, A_R), (X_FF + 0.1, A_R), (X_FF + 0.1, 0)])
    s = s.cut(funnel)                                                                                # one 45 degree cone from the pocket to the aperture: prints without support
    for a in CLAMP_ANGLES:                                                                           # clamp screws: holes from the rear, nut recesses open to the front
        y, z = at_angle(CLAMP_R, a)
        s = s.cut(cyl_x(X_CELL_REAR - 0.1, X_CELL_REAR + NUT_WALL + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(about_axis(hexagon(X_CELL_REAR + NUT_WALL, 0.1, CLAMP_R), a))
    return s


def make_tube():
    xr, xf = X_TUBE_REAR, X_TF - T_FL
    s = cyl_x(xr, xf + 0.1, 0, Z_AX, TUBE_R)
    s = s.fuse(plate(xr, xr + FLANGE_L, TUBE_R, ADJ_ANGLES, ADJ_R + LUG_OUT))
    for a in ADJ_ANGLES:
        s = s.fuse(gusset(xr + FLANGE_L, TUBE_R - 1.0, ADJ_R + LUG_OUT, a))
    s = s.fuse(plate(xf, X_TF, SPIG_R, CLAMP_ANGLES, CLAMP_R + LUG_OUT))
    s = s.fuse(cyl_x(X_TF - 0.1, X_SEAT, 0, Z_AX, SPIG_R))
    s = s.cut(cyl_x(xr - 0.1, X_SEAT + 0.1, 0, Z_AX, TUBE_BORE_D / 2.0))
    groove = box(xr - 0.1, xr + SPIGOT_L - (G_NOM - G_RANGE) + 1.0, -COLKEY_GROOVE_W / 2.0, COLKEY_GROOVE_W / 2.0, Z_AX + TUBE_BORE_D / 2.0 - 0.2, Z_AX + TUBE_BORE_D / 2.0 + COLKEY_GROOVE_D)
    s = s.cut(about_axis(groove, COLKEY_ANGLE))                                                    # the collar's key slides in this groove (the full travel of the spigot)
    s = s.cut(cyl_z(-SPIG_R - 1.0, SPIG_R + 1.0, xf + T_FL / 2.0, 0.0, VENT_D))                    # vent holes top and bottom, between the fibre and the lens
    for a in ADJ_ANGLES:
        y, z = at_angle(ADJ_R, a)
        s = s.cut(cyl_x(xr - 0.1, xr + FLANGE_L + (ADJ_R + LUG_OUT - TUBE_R + 1.0) + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(nut_pocket(xr + NUT_WALL, xr + NUT_WALL + NUT_SLOT_T, a, ADJ_R, ADJ_R + LUG_OUT + 1.0))
    for a in CLAMP_ANGLES:
        y, z = at_angle(CLAMP_R, a)
        s = s.cut(cyl_x(xf - 0.1, X_TF + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(cyl_x(xf - 0.1, xf + CB_DEPTH, y, z, CB_D / 2.0))
    return s


def make_collar():
    x0, x1 = X_COL_REAR, X_PLATE_FRONT
    s = plate(x0, x1, COLLAR_R, ADJ_ANGLES, ADJ_R + LUG_OUT)
    s = s.fuse(cyl_x(x1 - 0.1, x1 + SPIGOT_L, 0, Z_AX, SPIGOT_D / 2.0))
    rib = box(x1 - 0.1, x1 + SPIGOT_L, -COLKEY_W / 2.0, COLKEY_W / 2.0, Z_AX + SPIGOT_D / 2.0 - 0.3, Z_AX + SPIGOT_D / 2.0 + COLKEY_H)
    s = s.fuse(about_axis(rib, COLKEY_ANGLE))                                                      # the key
    s = s.cut(cyl_x(x1, x1 + SPIGOT_L + 0.1, 0, Z_AX, SPIGOT_BORE_D / 2.0))
    bore = cyl_x(x0 - 2.0, x0 + SEAT_DEPTH, 0, Z_AX, (BODY_D + FIT) / 2.0)
    bore = bore.fuse(cyl_x(x0 + SEAT_DEPTH - 0.1, x1 + 2.0, 0, Z_AX, (NOSE_D + FIT) / 2.0))
    bore = bore.fuse(box(x0 + SEAT_DEPTH - 0.1, x1 + 2.0, -(KEY_W + FIT) / 2, (KEY_W + FIT) / 2, Z_AX, Z_AX + KEY_TOP_R + 0.1))
    bore.rotate(V(X_TIP, 0, Z_AX), V(0, 0, 1), TILT_DEG)
    s = s.cut(bore)
    for a in ADJ_ANGLES:
        cut = cyl_x(x0 - 0.1, x0 + ROOF_T + 0.1, 0, Z_AX + ADJ_R, 4.4 / 2.0)
        for (xa, xb, w) in ((x0 + ROOF_T, x0 + ROOF_T + POCKET_H, POCKET_W), (x0 + ROOF_T + POCKET_H - 0.05, x1 + 0.1, THROAT_W)):
            cut = cut.fuse(box(xa, xb, -w / 2.0, w / 2.0, Z_AX + ADJ_R, Z_AX + ADJ_R + LUG_OUT + 1.0))
            cut = cut.fuse(cyl_x(xa, xb, 0, Z_AX + ADJ_R, w / 2.0))
        s = s.cut(about_axis(cut, a))
        xb = x0 + ROOF_T + POCKET_H
        for sy in (1, -1):
            yc = sy * (THROAT_W / 2.0 + 0.1 + CRUSH_W / 2.0)
            s = s.fuse(about_axis(box(xb - CRUSH_H, xb + 0.05, yc - CRUSH_W / 2.0, yc + CRUSH_W / 2.0, Z_AX + ADJ_R - 2.2, Z_AX + ADJ_R + 2.2), a))
    return s


def make_connector():
    t = X_TIP
    s = cyl_x(t - SUPPORT_LEN, t, 0, Z_AX, 2.45 / 2.0)
    s = s.fuse(cyl_x(t - SUPPORT_LEN - NOSE_LEN, t - SUPPORT_LEN, 0, Z_AX, NOSE_D / 2.0))
    s = s.fuse(box(t - SUPPORT_LEN - NOSE_LEN, t - SUPPORT_LEN - NOSE_LEN + KEY_LEN, -KEY_W / 2.0, KEY_W / 2.0, Z_AX, Z_AX + KEY_TOP_R))
    s = s.fuse(cyl_x(t - SUPPORT_LEN - NOSE_LEN - 12.0, t - SUPPORT_LEN - NOSE_LEN, 0, Z_AX, BODY_D / 2.0))
    s.rotate(V(t, 0, Z_AX), V(0, 0, 1), TILT_DEG)
    return s


def make_lens():
    cyl = Part.makeCylinder(LENS["od"] / 2.0, LENS["tc"], V(X_SEAT, 0, Z_AX), V(1, 0, 0))
    return cyl.common(Part.makeSphere(LENS_R, V(X_SEAT + LENS["tc"] - LENS_R, 0, Z_AX)))


def load_flange():
    """The vendor CAD, turned into this frame: (x, y, z) -> (X, Y, Z) = (z, x, y)."""
    doc = FreeCAD.openDocument(FLANGE_FILE)
    shape = [o for o in doc.Objects if o.TypeId == "Part::Feature"][0].Shape.copy()
    FreeCAD.closeDocument(doc.Name)
    shape.transformShape(FreeCAD.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1))
    return shape


def overlap(a, b):
    return a.common(b).Volume


def screws():
    """M3 x 8 truss screws from the rear of the ring (head and 3 mm shank to the flange's tapped depth) and the two M3 x 10 clamp screws (head recessed in the
    tube's lug, tip to 1.3 mm past the nut's front face), as solids for the checks."""
    ring_screws, clamp_screws = [], []
    for sy in (1, -1):
        for sz in (1, -1):
            sh = cyl_x(X_CELL_REAR - HEAD_H, X_CELL_REAR, sy * LUG_HOLE, sz * LUG_HOLE, HEAD_D / 2.0)
            sh = sh.fuse(cyl_x(X_CELL_REAR, X_CELL_REAR + 8.0, sy * LUG_HOLE, sz * LUG_HOLE, 1.5))
            ring_screws.append(sh)
    for a in CLAMP_ANGLES:
        y, z = at_angle(CLAMP_R, a)
        xh = X_TF - T_FL + CB_DEPTH                                            # the head's seat in the lug
        clamp_screws.append(cyl_x(xh - HEAD_H, xh, y, z, HEAD_D / 2.0).fuse(cyl_x(xh, xh + 10.0, y, z, 1.5)))
    return ring_screws, clamp_screws


def main():
    cell, tube, collar, lens, conn = make_cell(), make_tube(), make_collar(), make_lens(), make_connector()
    parts = {"cell": cell, "tube": tube, "collar": collar}
    doc = FreeCAD.newDocument("collimator_v1")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-7s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "collimator_v1_%s.stl" % name))
    doc.recompute()
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    # print orientations: cell with the ring's rear face down (the optical axis up: -90 about Y puts the rear at the bed... see below), tube front face down
    rotations = {"cell": -90.0, "tube": -90.0, "collar": -90.0}
    for name, angle in rotations.items():
        sh = parts[name].copy()
        sh.rotate(V(0, 0, 0), V(0, 1, 0), angle)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "collimator_v1_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-7s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))

    print("\nlayout (X = the flange's z): window %.2f, lens apex %.2f (%.2f from the window), cell front %.2f, cone %.2f to %.2f, lens flat face %.2f, ring %.1f to 0, "
          "tube lugs' front face %.2f, fibre tip %.2f, collar front %.2f, tube rear %.2f, collar rear %.2f; connector rear %.2f" % (
              WINDOW_X, X_APEX, WINDOW_X - X_APEX, X_FF, X_CONE_BORE, X_CONE_AP, X_SEAT, X_CELL_REAR, X_TF, X_TIP, X_PLATE_FRONT, X_TUBE_REAR, X_COL_REAR, X_TIP - SUPPORT_LEN - NOSE_LEN - 12.0))
    print("spigot in the pocket: %.1f mm (version 0: 8.0 mm, 9.5 mm from the lugs); tube body %.1f mm (version 0: 26.2 mm)" % (
        X_SEAT - X_CELL_REAR, (X_TF - T_FL) - X_TUBE_REAR))
    print("collar's spigot front, nominal and nearest: %.1f / %.1f; the tube's front lugs' rear face %.1f" % (
        X_TUBE_REAR + SPIGOT_L - G_NOM, X_TUBE_REAR + SPIGOT_L - (G_NOM - G_RANGE), X_TF - T_FL))
    print("overlaps (mm3, 0 = clear): cell/tube %.3f  cell/lens %.3f  tube/lens %.3f  collar/tube %.3f  collar/cell %.3f  collar/lens %.3f" % (
        overlap(cell, tube), overlap(cell, lens), overlap(tube, lens), overlap(collar, tube), overlap(collar, cell), overlap(collar, lens)))
    for g in (G_NOM - G_RANGE, G_NOM + G_RANGE):
        c = collar.copy()
        c.translate(V(G_NOM - g, 0, 0))
        print("   collar at gap %.1f: collar/tube %.3f" % (g, overlap(c, tube)))
    print("lens vs cell: closest %.3f mm (0 = the lens rim rests on the cone); gap between the lens and the cone at the aperture %.2f mm, at r 11.8 mm %.2f mm" % (
        lens.distToShape(cell)[0], (X_CONE_AP - (X_SEAT + LENS_T(A_R))), (X_RIM + (LENS_RIM_R - 11.8)) - (X_SEAT + LENS_T(11.8))))
    print("connector envelope vs collar: %.4f mm3 (0 = the bore is clear)" % overlap(conn, collar))
    ring_screws, clamp_screws = screws()
    rs = sum(overlap(s, cell) + overlap(s, tube) for s in ring_screws)
    cs = sum(overlap(s, cell) + overlap(s, tube) for s in clamp_screws)
    print("ring screw heads vs the tube: %.3f mm3, closest %.2f mm; clamp screws (D3) through the tube's lugs and the ring's holes and recesses: overlap %.3f mm3 (0 = clear), "
          "tip %.1f mm past the ring's front face" % (sum(overlap(s, tube) for s in ring_screws), min(s.distToShape(tube)[0] for s in ring_screws), cs,
                                                      (X_TF - T_FL + CB_DEPTH) + 10.0))
    # the nut: thickness 2.6 in its recess (X from the floor, -2.8, to -0.2): turns do not matter, the recess's hexagon holds it
    nut_ov = {0.0: 0.0, 4.0: 0.0}
    for a in CLAMP_ANGLES:
        pts = [V(X_CELL_REAR + NUT_WALL + 0.1, (M3_NUT_AF / math.sqrt(3.0)) * math.cos(math.radians(60 * i)),
                 Z_AX + CLAMP_R + (M3_NUT_AF / math.sqrt(3.0)) * math.sin(math.radians(60 * i))) for i in range(6)]
        pts.append(pts[0])
        n = Part.Face(Part.makePolygon(pts)).extrude(V(M3_NUT_T, 0, 0))
        n = n.cut(cyl_x(X_CELL_REAR, 0.5, 0, Z_AX + CLAMP_R, 1.5))
        for turn in (0.0, 4.0):
            m = n.copy()
            m.rotate(V(X_CELL_REAR, 0, Z_AX + CLAMP_R), V(1, 0, 0), turn)
            nut_ov[turn] += overlap(about_axis(m, a), cell)
    print("clamp nuts in their recesses: overlap %.3f mm3 square in (0 = clear), %.3f mm3 turned 4 degrees (the corners meet the walls: it cannot turn)" % (nut_ov[0.0], nut_ov[4.0]))

    # air: the ring's windows
    area = sum(0.5 * (VENT_R1 ** 2 - VENT_R0 ** 2) * math.radians(a1 - a0) for a0, a1 in WINDOWS)
    gap = math.pi * (19.0 ** 2 - CELL_R ** 2)
    print("ring windows: %.0f mm2 of opening (the annulus between the core and the flange's lugs: %.0f mm2); tube vents 2 x %.1f mm" % (area, gap, VENT_D))

    # checks against the flange CAD
    flange = load_flange()
    unit = cell.fuse(tube).fuse(collar)
    out = {}
    for name, sh in (("cell", cell), ("tube", tube), ("collar", collar), ("lens", lens), ("ring screws", None), ("clamp screws", None)):
        if sh is None:
            sh = ring_screws[0] if name.startswith("ring") else clamp_screws[0]
            for extra in (ring_screws[1:] if name.startswith("ring") else clamp_screws[1:]):
                sh = sh.fuse(extra)
        ov = overlap(flange, sh)
        print("  %-13s vs flange: overlap %.3f mm3, closest %.2f mm" % (name, ov, flange.distToShape(sh)[0] if ov < 1e-6 else 0.0))
    core = cell.common(box(0.001, 30, -30, 30, -30, 30))
    print("  the cell's core (X > 0) vs flange: closest %.2f mm" % flange.distToShape(core)[0])
    print("  ring's front face against the flange: touching along the lugs' faces (closest %.3f mm)" % flange.distToShape(cell)[0])
    # the flange's tapped holes: a D2.4 pin 5.4 mm deep must be clear of the flange at each of them
    pin = None
    for sy in (1, -1):
        for sz in (1, -1):
            p = cyl_x(0.05, 5.4, sy * LUG_HOLE, sz * LUG_HOLE, 1.2)
            pin = p if pin is None else pin.fuse(p)
    print("flange's M3 holes: a D2.4 x 5.4 pin at each of (+-%.1f, +-%.1f) overlaps the flange by %.3f mm3 (0 = the holes are where the ring's holes are)" % (
        LUG_HOLE, LUG_HOLE, overlap(flange, pin)))
    print("insertion: the unit moved forward from 30 mm behind its place (overlap mm3 / closest mm, the cell with the lens, tube and collar):")
    row = []
    for d in (30.0, 20.0, 10.0, 5.0, 2.0, 1.0, 0.0):
        s = unit.copy()
        s.translate(V(-d, 0, 0))
        ov = overlap(flange, s)
        row.append("%.0f: %.3f/%s" % (d, ov, "%.2f" % flange.distToShape(s)[0] if ov < 1e-6 else "-"))
    print("   " + "  ".join(row))
    fb = unit.BoundBox
    behind = unit.common(box(-200, 0.0, -100, 100, -100, 100))
    rmax = max(math.hypot(v.Point.y, v.Point.z) for v in behind.Vertexes)
    print("the unit's greatest radius behind the flange's face: %.1f mm (the tube's bore %.1f); in front of it %.1f mm (the flange's lugs from 19.0)" % (
        rmax, TUBE_ID / 2.0, max(math.hypot(v.Point.y, v.Point.z) for v in unit.common(box(0.0, 60, -100, 100, -100, 100)).Vertexes)))
    print("assembled unit (without the lens): X from %.1f to %.1f; with the connector to %.1f; the laser module and driver board behind that, in the rest of the 120 mm "
          "between the flanges' inner faces: %.1f mm behind the connector's rear" % (fb.XMin, fb.XMax, X_TIP - SUPPORT_LEN - NOSE_LEN - 12.0, 120.0 + (X_TIP - SUPPORT_LEN - NOSE_LEN - 12.0)))

    view = FreeCAD.newDocument("collimator_v1_view")
    for name, shape in (("flange_copy_vendor_geometry", flange), ("cell", cell), ("tube", tube), ("collar", collar), ("lens", lens), ("connector", conn),
                        ("ring_screws", ring_screws[0].fuse(ring_screws[1]).fuse(ring_screws[2]).fuse(ring_screws[3])), ("clamp_screws", clamp_screws[0].fuse(clamp_screws[1]))):
        o = view.addObject("Part::Feature", name)
        o.Shape = shape
    view.recompute()
    view.saveAs(os.path.join(HERE, "collimator_v1_view.FCStd"))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "collimator_v1.FCStd"))


main()
