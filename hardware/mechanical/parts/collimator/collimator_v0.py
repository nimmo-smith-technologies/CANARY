# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Collimator version 0 (issue #5): fibre connector, focus collar and lens in one printed assembly, mounted on the rail of the fibre test jig
(fibre_jig.py) in place of its carriage, so that holograms can be recorded on the bench. Version 1 mounts in the housing.
(collimator_v0_front_ring.py is the earlier form of this design, with a separate retaining ring at the front, kept as a backup.)

All dimensions in mm, built by FreeCAD 1.1.4 in headless mode. The axes are the fibre jig's: X is the optical axis (the fibre at small X,
the camera head at large X), Z is up, the optical axis is Z_AX above the underside of the base, and Y points to the left looking along +X.

Three printed parts:

  cell    the front of the assembly, with the block that rides the jig's rail (locked by two M3 screws that land in the rail's existing
          dimples). The lens (lens 2, coated) is loaded from the rear and sits with its curved face against a conical seat at the front of
          the cell: a 45 degree funnel whose upper edge touches the lens near its rim, which centres it. The cell has two lugs (at the
          sides) with M3 nuts in slots (a hexagonal pocket at the end of a radial slot, open to the outside). Print front face down: the funnel prints as a funnel, with no support.
  tube    its front end is a spigot that slides into the cell's bore and presses on the lens's flat face (a smooth face when the tube is
          printed front face down); two lugs carry the screws that pull the tube to the cell (heads recessed in the lugs' rear faces,
          reached from the rear). There is no hard stop: the tube stands off the cell by about 1 mm, and is tightened until the lens
          is held, so the position of the lens depends only on the funnel and the thickness of the lens does not matter. Three lugs at the rear
          flange carry the nuts of the focus screws. The tube is solid (vent holes between the fibre and the lens are left out for now).
          Print front face down (the spigot's face on the bed); the two front lugs need a little support under them.
  collar  (print with its rear face on the bed) plate holding the FC/APC connector in a keyed seat (the keyway runs right through the plate, so that it prints without support), yawed so that the beam leaves along
          the axis, with a hollow spigot that slides in the tube. The collar is moved along the axis by three M3 screws, 120 degrees apart: the
          head of each is held in a slot in the collar (recessed behind a thin skin, driver access through a hole in the skin) and its thread
          runs in an M3 nut in the tube's rear flange, so turning the screws moves the collar both ways, 0.5 mm a turn. Tightening all three
          equally leaves it fixed.

Every nut sits in a hexagonal pocket at the end of a slot to the outside (the nut slides in along the radius and cannot turn). The nuts have a
flat towards the centreline, which puts them closer to it than with a corner inwards. The screws and nuts are in lugs rather than in a full
circle, with rounded profiles.

Hardware: 5 x M3 x 10 truss screw (2 clamp, 3 collar), 2 x M3 x 8 truss screw (rail locks), 7 x M3 nut. The kit that the jig uses.
The lock screws cannot be recessed: their tips must reach the rail, so with an M3 x 8 the head stands proud of the block wall.

Set-up: the block is placed on the rail where the two lock screws meet a pair of dimples in the rail: the front of the cell is then about 8.5,
13.5, 18.5 or 23.5 mm from the sensor (the dimples for 5, 10, 15 and 20 mm of the carriage). Distance between the connector's fibre tip and the
lens's flat face: FIBRE_TO_FLAT (focal-length jig, lens 2); the collar moves it by +-1.5 mm.

Run:  flatpak run --filesystem=<repo> --env=COLL_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD collimator_v0.py
Writes collimator_v0.FCStd and one STL per part into ../../exports/stl/collimator/ (plus print-oriented copies in print/).
The checks against the fibre jig read ../test-jigs/fibre_jig.FCStd (run fibre_jig.py first).
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("COLL_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "collimator"))
JIG_FILE = os.path.normpath(os.path.join(HERE, "..", "test-jigs", "fibre_jig.FCStd"))

# ---- the fibre jig (copied from fibre_jig.py: the base, rail and camera head must match it) ---------------------------------
BASE_T, RAIL_W, RAIL_H = 5.0, 14.0, 7.0
Z_RAIL_TOP = BASE_T + RAIL_H
Z_AX = 30.0
XS = 61.5                         # x of the sensor surface
CLEAR = 0.25                      # clearance each side of the rail inside the block
BLOCK_L, BLOCK_W, BODY_TOP = 22.0, 28.0, Z_RAIL_TOP + 5.0
LOCK_X_FROM_REAR = 8.0            # the jig's carriage has its lock screws 8 mm from its rear face (its length is BLOCK_L)
JIG_DIMPLE_X0 = XS - 3.47 - 14.0  # the jig's dimple for a carriage distance d is at x = JIG_DIMPLE_X0 - d
D_NOMINAL = 10                    # the dimple pair the block is built for (the others are 5 mm steps)

# ---- M3 hardware ------------------------------------------------------------------------------------------------------------
M3_CLEAR, M3_NUT_AF, M3_NUT_T = 3.2, 5.8, 2.6
NUT_POCKET_CLEAR = 0.10           # a nut pocket is a hexagon of this much more across the flats, so a nut cannot turn in it
NUT_RC = (M3_NUT_AF + NUT_POCKET_CLEAR) / math.sqrt(3.0)   # corner radius of a nut pocket; its flats face the centreline, corners along the tangent
LUG_W = 2.0 * NUT_RC + 4.2        # tangential width of a lug: the nut slot (corner to corner) and 2.1 mm of wall each side
LUG_OUT = 3.9                     # a lug reaches this far beyond the screw axis
LUG_R_OUT, LUG_R_IN = 2.0, 2.5    # radii of the lug's outer corners and of the fillets where a lug meets its core
HEAD_D, HEAD_H = 5.7, 1.7         # truss head
CB_D, CB_DEPTH = 6.4, 2.2         # counterbore for a recessed head
NUT_WALL = 1.6
NUT_SLOT_T = M3_NUT_T + 0.2       # thickness of a nut slot
CORNER = M3_NUT_AF / math.cos(math.radians(30.0))

# ---- lens 2 (measured by Alex, 2026-11-13: outer diameter, centre and edge thickness; flat face towards the fibre) ----------------
LENS = dict(od=25.38, tc=11.4, te=7.65)
LENS1 = dict(od=25.0, tc=9.8, te=7.3)          # for the stand-off check only
FIBRE_TO_FLAT = 38.9              # measured on the focal-length jig, finite-source corrected (#5)
BORE_D = 25.8                     # lens pocket
SPIG_R = (BORE_D - 0.2) / 2.0     # the tube's spigot in the pocket
CELL_R = 15.5                     # core of the cell around the lens pocket
CONE_R_MAX, CH = 11.8, 1.2        # the funnel's upper edge radius (where it touches the lens) and its 45 degree depth
A_R = CONE_R_MAX - CH             # the funnel's aperture
FRONT_T = 2.0                     # cell front face to the funnel's upper edge
CLAMP_R = BORE_D / 2.0 + 1.2 + (M3_NUT_AF + NUT_POCKET_CLEAR) / 2.0     # clamp screws: the nut's inner flat 1.2 mm from the lens pocket (17.05)
CLAMP_ANGLES = (0.0, 180.0)       # degrees from +Y towards +Z: the two sides (the other positions clash with the rail or the rear lugs)
T_FL = 5.0                        # thickness of the tube's front lugs
G_CLAMP = 1.5                     # nominal stand-off of the tube's front lugs from the cell's rear face


def lens_geometry(p):
    r = p["od"] / 2.0
    s = p["tc"] - p["te"]
    R = (r * r + s * s) / (2.0 * s)
    return R, (lambda rho: p["tc"] - (R - math.sqrt(R * R - rho * rho)))


LENS_R, LENS_T = lens_geometry(LENS)
CONTACT_T = LENS_T(CONE_R_MAX)                  # lens thickness at the funnel's contact circle

# ---- connector (measured by Alex, 2026-11-13) and its seat ------------------------------------------------------------------
SUPPORT_LEN = 4.0                 # plastic support beyond the nose face
NOSE_D, NOSE_LEN, BODY_D = 5.8, 3.8, 6.8
KEY_W, KEY_LEN, KEY_TOP_R = 2.0, 2.0, 3.4
FIT = 0.20                        # diametral clearance for printed bores (adjust after a test print)
T_COL = 6.0                       # collar plate thickness
SEAT_DEPTH = 2.0                  # D6.8 counterbore depth
FERRULE_PROTRUDE = SUPPORT_LEN - (T_COL - SEAT_DEPTH - NOSE_LEN)     # tip beyond the collar's front face
TILT_DEG = 3.7                    # the beam leaves 3.7 degrees to the right of the connector axis (looking along the beam): turn the bore left

# ---- tube, collar, adjusters ------------------------------------------------------------------------------------------------
TUBE_R = 12.0
TUBE_BORE_D = 18.3                # the tube's bore (as printed on the first print)
SLIDE_CLEAR = 0.15                # diametral clearance of the collar's spigot in it (0.3 on the first print was loose enough to wander: a play of
                                  # 0.15 mm each way over 16 mm moves the fibre tip and tilts the beam); only the collar changes
SPIGOT_D, SPIGOT_BORE_D, SPIGOT_L = TUBE_BORE_D - SLIDE_CLEAR, 14.0, 20.0     # the 20 mm spigot keeps at least 16.5 mm of it in the tube at the far end of the travel
FLANGE_L = 9.0
COLLAR_R = 11.5                   # core of the collar around the connector seat and the spigot; the adjuster screws sit in lugs
ADJ_R = TUBE_BORE_D / 2.0 + 1.2 + (M3_NUT_AF + NUT_POCKET_CLEAR) / 2.0   # adjuster screws: the nut's inner flat 1.2 mm from the tube bore (13.3)
ADJ_ANGLES = (90.0, 210.0, 330.0) # three, 120 degrees apart (degrees from +Y towards +Z)
G_NOM, G_RANGE = 2.0, 1.5         # gap between the collar's front face and the tube's rear face: nominal and travel each way
ROOF_T, POCKET_H, THROAT_W, POCKET_W = 1.2, 1.9, 3.5, 6.2     # the head slot is 1.9 mm deep (a 1.7 mm head: 0.2 mm of play along the axis; 2.0 left 0.3)

# ---- helpers ----------------------------------------------------------------------------------------------------------------


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_y(y0, y1, x, z, d):
    return Part.makeCylinder(d / 2.0, y1 - y0, V(x, y0, z), V(0, 1, 0))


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
    """Rectangular lug along the radius at the angle, from r_in to r_out, LUG_W wide."""
    return about_axis(box(x0, x1, -LUG_W / 2.0, LUG_W / 2.0, Z_AX + r_in, Z_AX + r_out), angle)


def round_edges(shape, x0, x1, core_r):
    """Fillet the edges parallel to the optical axis that run the whole thickness of a plate: the outer corners of the lugs (radius
    LUG_R_OUT) and the junctions of the lugs with the core (LUG_R_IN, concave)."""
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
    """Round core with lugs at the angles, edges rounded."""
    s = cyl_x(x0, x1, 0, Z_AX, core_r)
    for a in angles:
        s = s.fuse(lug(x0, x1, a, core_r - 3.0, r_out))
    return round_edges(s.removeSplitter(), x0, x1, core_r)


def gusset(x_face, r_in, r_out, angle):
    """Wedge under a lug (the lug's face at x_face, on the side that prints downwards): 45 degrees from the lug's outer end to the tube, so
    that it prints without support."""
    w = LUG_W - 2.0 * LUG_R_OUT
    pts = [V(x_face, -w / 2.0, Z_AX + r_in), V(x_face, -w / 2.0, Z_AX + r_out), V(x_face + (r_out - r_in), -w / 2.0, Z_AX + r_in)]
    pts.append(pts[0])
    return about_axis(Part.Face(Part.makePolygon(pts)).extrude(V(0, w, 0)), angle)


def nut_pocket(x0, x1, angle, r_c, r_out):
    """Slot for an M3 nut with its axis at radius r_c: a hexagon at r_c with a flat towards the centreline (and one away from it, corners along
    the tangent), and a slot as wide as the corners from there outwards to r_out, so the nut slides in along the radius, with its corners
    against the slot's sides, and sits in the hexagon, which stops it turning. The nut is closer to the centreline than with a corner inwards."""
    pts = [V(x0, NUT_RC * math.cos(math.radians(60 * i)), Z_AX + r_c + NUT_RC * math.sin(math.radians(60 * i))) for i in range(6)]
    pts.append(pts[0])
    hexa = Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))
    slot = box(x0, x1, -NUT_RC, NUT_RC, Z_AX + r_c, Z_AX + r_out)
    return about_axis(hexa.fuse(slot), angle)


def channel(s, x0, x1):
    return s.cut(box(x0 - 0.1, x1 + 0.1, -RAIL_W / 2 - CLEAR, RAIL_W / 2 + CLEAR, BASE_T - 0.1, Z_RAIL_TOP + CLEAR))


def lock_screws(s, xl, zl):
    """M3 lock screws through the block walls, tips on the rail (as the jig's carriage): nut in a slot on the inner face of each wall."""
    y_in = RAIL_W / 2 + CLEAR
    slot_w = M3_NUT_AF + NUT_POCKET_CLEAR
    for sgn in (1, -1):
        ya, yb = (y_in - 0.1, BLOCK_W / 2 + 0.1) if sgn > 0 else (-BLOCK_W / 2 - 0.1, -y_in + 0.1)
        s = s.cut(cyl_y(ya, yb, xl, zl, M3_CLEAR))
        na, nb = (y_in - 0.1, y_in + M3_NUT_T) if sgn > 0 else (-y_in - M3_NUT_T, -y_in + 0.1)
        s = s.cut(box(xl - slot_w / 2, xl + slot_w / 2, na, nb, BASE_T - 0.1, zl + CORNER / 2 + 0.1))
    return s

# ---- positions --------------------------------------------------------------------------------------------------------------


X_LOCK = JIG_DIMPLE_X0 - D_NOMINAL                   # lock screw axis, over the dimple pair for D_NOMINAL
X_FF = X_LOCK - LOCK_X_FROM_REAR + BLOCK_L            # front face of the cell and the block (where the jig carriage's front face would be)
X_EDGE = X_FF - FRONT_T                               # the funnel's upper edge, where it touches the lens
X_SEAT = X_EDGE - CONTACT_T                           # the lens's flat face
X_CELL_REAR = X_LOCK - 4.2                            # 3 mm of block behind the lock screws' nut slots
X_TF = X_CELL_REAR - G_CLAMP                          # front face of the tube's lugs (the spigot goes on from here to the lens)
X_TIP = X_SEAT - FIBRE_TO_FLAT
X_PLATE_FRONT = X_TIP - FERRULE_PROTRUDE              # collar front face (nominal position)
X_COL_REAR = X_PLATE_FRONT - T_COL
X_TUBE_REAR = X_PLATE_FRONT + G_NOM

# ---- parts ------------------------------------------------------------------------------------------------------------------


def make_cell():
    s = plate(X_CELL_REAR, X_FF, CELL_R, CLAMP_ANGLES, CLAMP_R + LUG_OUT)
    s = s.fuse(box(X_CELL_REAR, X_FF, -BLOCK_W / 2, BLOCK_W / 2, BASE_T, BODY_TOP))
    s = s.fuse(box(X_CELL_REAR, X_FF, -BLOCK_W / 2, BLOCK_W / 2, BODY_TOP - 0.1, Z_AX - 6.0))     # the block's full width up to the core: no sliver
    s = channel(s, X_CELL_REAR, X_FF)
    s = lock_screws(s, X_LOCK, (BASE_T + Z_RAIL_TOP) / 2.0)
    s = s.cut(cyl_x(X_CELL_REAR - 0.1, X_EDGE, 0, Z_AX, BORE_D / 2.0))                              # lens pocket, open at the rear
    funnel = revolve_x([(X_EDGE, 0), (X_EDGE, CONE_R_MAX), (X_EDGE + CH, A_R), (X_FF + 0.1, A_R), (X_FF + 0.1, 0)])
    funnel.translate(V(0, 0, Z_AX))
    s = s.cut(funnel)                                                                                # the conical seat and the aperture
    for a in CLAMP_ANGLES:                                                                           # clamp screws: through holes and nut pockets
        y, z = at_angle(CLAMP_R, a)
        s = s.cut(cyl_x(X_CELL_REAR - 0.1, X_FF + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(nut_pocket(X_CELL_REAR + NUT_WALL, X_CELL_REAR + NUT_WALL + NUT_SLOT_T, a, CLAMP_R, CLAMP_R + LUG_OUT + 1.0))
    return s


def make_tube():
    xr, xf = X_TUBE_REAR, X_TF - T_FL                                                                # rear face and the front lugs' rear face
    s = cyl_x(xr, xf + 0.1, 0, Z_AX, TUBE_R)
    s = s.fuse(plate(xr, xr + FLANGE_L, TUBE_R, ADJ_ANGLES, ADJ_R + LUG_OUT))                       # rear flange: three lugs
    for a in ADJ_ANGLES:
        s = s.fuse(gusset(xr + FLANGE_L, TUBE_R - 1.0, ADJ_R + LUG_OUT, a))                           # printed front face down: no support under the lugs
    s = s.fuse(plate(xf, X_TF, SPIG_R, CLAMP_ANGLES, CLAMP_R + LUG_OUT))                            # front lugs
    s = s.fuse(cyl_x(X_TF - 0.1, X_SEAT, 0, Z_AX, SPIG_R))                                          # spigot, to the lens's flat face
    s = s.cut(cyl_x(xr - 0.1, X_SEAT + 0.1, 0, Z_AX, TUBE_BORE_D / 2.0))                            # bore: the collar's spigot, the beam; open to the lens
    for a in ADJ_ANGLES:                                                                             # adjuster nuts in the flange lugs
        y, z = at_angle(ADJ_R, a)
        s = s.cut(cyl_x(xr - 0.1, xr + FLANGE_L + (ADJ_R + LUG_OUT - TUBE_R + 1.0) + 0.1, y, z, M3_CLEAR / 2.0))   # through the flange and its gusset
        s = s.cut(nut_pocket(xr + NUT_WALL, xr + NUT_WALL + NUT_SLOT_T, a, ADJ_R, ADJ_R + LUG_OUT + 1.0))
    for a in CLAMP_ANGLES:                                                                           # clamp screws: heads recessed in the lugs' rear faces
        y, z = at_angle(CLAMP_R, a)
        s = s.cut(cyl_x(xf - 0.1, X_TF + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(cyl_x(xf - 0.1, xf + CB_DEPTH, y, z, CB_D / 2.0))
    return s                                                                                         # (vent holes: left out for now)


def make_collar():
    x0, x1 = X_COL_REAR, X_PLATE_FRONT
    s = plate(x0, x1, COLLAR_R, ADJ_ANGLES, ADJ_R + LUG_OUT)                                          # core and three lugs for the adjusters
    s = s.fuse(cyl_x(x1 - 0.1, x1 + SPIGOT_L, 0, Z_AX, SPIGOT_D / 2.0))
    s = s.cut(cyl_x(x1, x1 + SPIGOT_L + 0.1, 0, Z_AX, SPIGOT_BORE_D / 2.0))
    # connector seat: D6.8 counterbore from the rear face, D5.8 nose bore through, keyway on top; the whole bore is turned about the fibre
    # tip, and runs well past both faces so that the turned end caps leave no skin across the bore
    bore = cyl_x(x0 - 2.0, x0 + SEAT_DEPTH, 0, Z_AX, (BODY_D + FIT) / 2.0)
    bore = bore.fuse(cyl_x(x0 + SEAT_DEPTH - 0.1, x1 + 2.0, 0, Z_AX, (NOSE_D + FIT) / 2.0))
    bore = bore.fuse(box(x0 + SEAT_DEPTH - 0.1, x1 + 2.0, -(KEY_W + FIT) / 2, (KEY_W + FIT) / 2, Z_AX, Z_AX + KEY_TOP_R + 0.1))   # keyway right through: no roof, so no support
    bore.rotate(V(X_TIP, 0, Z_AX), V(0, 0, 1), TILT_DEG)
    s = s.cut(bore)
    # adjuster screw heads: driver hole through the roof, a slot for the head (open to the outside), a slot for the shank
    for a in ADJ_ANGLES:
        cut = cyl_x(x0 - 0.1, x0 + ROOF_T + 0.1, 0, Z_AX + ADJ_R, 4.4 / 2.0)
        for (xa, xb, w) in ((x0 + ROOF_T, x0 + ROOF_T + POCKET_H, POCKET_W), (x0 + ROOF_T + POCKET_H - 0.05, x1 + 0.1, THROAT_W)):
            cut = cut.fuse(box(xa, xb, -w / 2.0, w / 2.0, Z_AX + ADJ_R, Z_AX + ADJ_R + LUG_OUT + 1.0))
            cut = cut.fuse(cyl_x(xa, xb, 0, Z_AX + ADJ_R, w / 2.0))
        s = s.cut(about_axis(cut, a))
    return s


def make_connector():
    """Envelope of the FC/APC connector as seated: D2.45 support, D5.8 nose with the 2 mm key on its top at the rear, D6.8 body, all about
    the axis through the fibre tip turned by TILT_DEG."""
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

# ---- build, check, save, export ---------------------------------------------------------------------------------------------


def overlap(a, b):
    return a.common(b).Volume


def main():
    parts = {"cell": make_cell(), "tube": make_tube(), "collar": make_collar()}
    lens = make_lens()
    doc = FreeCAD.newDocument("collimator_v0")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-7s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "collimator_v0_%s.stl" % name))
    doc.recompute()
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    # print orientations: cell and tube front face down (+90 about Y: larger x lower), collar rear face down (-90)
    rotations = {"cell": 90.0, "tube": 90.0, "collar": -90.0}
    for name, angle in rotations.items():
        sh = parts[name].copy()
        sh.rotate(V(0, 0, 0), V(0, 1, 0), angle)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "collimator_v0_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-7s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "collimator_v0.FCStd"))

    print("\nlayout (x in the jig's frame): lens flat face %.2f, funnel edge %.2f, cell front %.2f (%.2f mm from the sensor; the lens apex %.2f), "
          "cell rear %.2f, tube lugs' front face %.2f, fibre tip %.2f, collar front %.2f, tube rear %.2f" % (
              X_SEAT, X_EDGE, X_FF, XS - X_FF, X_SEAT + LENS["tc"], X_CELL_REAR, X_TF, X_TIP, X_PLATE_FRONT, X_TUBE_REAR))
    print("lock screw axis x = %.2f; jig dimples at %s" % (X_LOCK, ", ".join("d=%d: %.2f" % (d, JIG_DIMPLE_X0 - d) for d in range(5, 35, 5))))
    r1, t1 = lens_geometry(LENS1)
    g1 = G_CLAMP + (t1(CONE_R_MAX) - CONTACT_T)               # a thinner lens puts its flat face further forward, so the tube goes forward too
    print("lens: sphere radius %.2f mm, thickness at the funnel's contact circle %.2f mm; the spigot goes %.1f mm into the pocket; tube lugs stand off "
          "%.2f mm (lens 1 would give %.2f mm)" % (LENS_R, CONTACT_T, X_SEAT - X_CELL_REAR, G_CLAMP, g1))
    for g in (G_NOM - G_RANGE, G_NOM, G_NOM + G_RANGE):
        # gap g = tube rear face minus collar front face; the screw head sits against the throat shoulder, 2.8 mm in front of the collar's rear face
        past_near = 10.0 - (T_COL - ROOF_T - POCKET_H) - g - NUT_WALL
        print("adjuster at gap %.1f mm (collar %+.1f mm from nominal): M3 x 10 tip %.2f mm past the nut's near face (nut %.1f thick; %.2f mm beyond "
              "its far face; hole through)" % (g, G_NOM - g, past_near, M3_NUT_T, past_near - M3_NUT_T))
    for g in (G_CLAMP - 0.6, G_CLAMP, G_CLAMP + 0.6):
        past_near = 10.0 - (T_FL - CB_DEPTH) - g - NUT_WALL
        print("clamp screw with the lugs %.2f mm off the cell: M3 x 10 tip %.2f mm past the nut's near face (nut %.1f thick; %.2f mm beyond its far face)" % (
            g, past_near, M3_NUT_T, past_near - M3_NUT_T))
    cell, tube, collar = parts["cell"], parts["tube"], parts["collar"]
    print("overlaps (mm3, 0 = clear): cell/tube %.3f  cell/lens %.3f  tube/lens %.3f  collar/tube %.3f  collar/cell %.3f  collar/lens %.3f" % (
        overlap(cell, tube), overlap(cell, lens), overlap(tube, lens), overlap(collar, tube), overlap(collar, cell), overlap(collar, lens)))
    for g in (G_NOM - G_RANGE, G_NOM + G_RANGE):
        c = collar.copy()
        c.translate(V(G_NOM - g, 0, 0))                                   # a smaller gap means the collar further forward
        print("   collar at gap %.1f: collar/tube %.3f" % (g, overlap(c, tube)))
    c0 = collar.copy()
    c0.translate(V(G_NOM, 0, 0))
    print("   collar touching the tube: collar/tube %.3f" % overlap(c0, tube))

    def nut(x0, r_c):
        rc = M3_NUT_AF / math.sqrt(3.0)
        pts = [V(x0, rc * math.cos(math.radians(60 * i)), Z_AX + r_c + rc * math.sin(math.radians(60 * i))) for i in range(6)]
        pts.append(pts[0])
        n = Part.Face(Part.makePolygon(pts)).extrude(V(M3_NUT_T, 0, 0))
        return n.cut(cyl_x(x0 - 0.1, x0 + M3_NUT_T + 0.1, 0, Z_AX + r_c, 1.5))
    for label, x0, r_c, angles, body in (("adjuster", X_TUBE_REAR + NUT_WALL + 0.1, ADJ_R, ADJ_ANGLES, tube),
                                         ("clamp", X_CELL_REAR + NUT_WALL + 0.1, CLAMP_R, CLAMP_ANGLES, cell)):
        res = []
        for turn in (0.0, 1.0, 2.0, 4.0):
            tot = 0.0
            for a in angles:
                n = nut(x0, r_c)
                n.rotate(V(x0, 0, Z_AX + r_c), V(1, 0, 0), turn)
                tot += overlap(about_axis(n, a), body)
            res.append("%.0f deg: %.3f" % (turn, tot))
        print("%s nuts in their pockets, overlap when turned (mm3): %s" % (label, "; ".join(res)))
    adj_bad, clamp_bad = 0.0, 0.0
    for a in ADJ_ANGLES:
        sh = about_axis(cyl_x(X_COL_REAR + ROOF_T + POCKET_H - HEAD_H, X_COL_REAR + ROOF_T + POCKET_H - HEAD_H + 10.0, 0, Z_AX + ADJ_R, 1.5), a)
        adj_bad += overlap(sh, tube) + overlap(sh, collar)
    for a in CLAMP_ANGLES:
        y, z = at_angle(CLAMP_R, a)
        sh = cyl_x(X_TF - T_FL + CB_DEPTH, X_TF - T_FL + CB_DEPTH + 10.0, y, z, 1.5)
        clamp_bad += overlap(sh, tube) + overlap(sh, cell)
    print("screw shanks (D3) against the parts they pass: adjusters %.3f, clamp %.3f mm3 (0 = clear)" % (adj_bad, clamp_bad))
    conn = make_connector()
    print("connector envelope vs collar: %.4f mm3 (0 = the bore is clear)" % overlap(conn, collar))
    if os.path.exists(JIG_FILE):
        jig = FreeCAD.openDocument(JIG_FILE)
        js = {o.Name: o.Shape for o in jig.Objects if hasattr(o, "Shape") and o.Shape.Solids and not o.Name.endswith("_print")}
        for shift_d in (0, 5, -5, -10):
            tr = V(shift_d, 0, 0)
            res = []
            for nm in ("base", "head_camera"):
                tot = 0.0
                for p in (cell, tube, collar, lens):
                    q = p.copy()
                    q.translate(tr)
                    tot += overlap(q, js[nm])
                res.append("%s %.3f" % (nm, tot))
            print("block moved by %+d mm (cell front %.1f mm from the sensor): overlap with the jig: %s" % (shift_d, XS - X_FF - shift_d, "; ".join(res)))
    bb = cell.fuse(tube).fuse(collar).BoundBox
    print("assembled (without the jig) %.1f x %.1f x %.1f mm, x from %.1f to %.1f" % (bb.XLength, bb.YLength, bb.ZLength, bb.XMin, bb.XMax))


main()
