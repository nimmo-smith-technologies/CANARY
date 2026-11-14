# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
BACKUP of the first collimator version 0: the lens is held by a separate retaining ring at the front (the lens seat is printed as the
ceiling of a bridge when the body is printed front-down; it is smooth when printed rear-down). Superseded by collimator_v0.py, where the
lens sits in a conical seat that is part of the cell and is held from the rear by the tube; kept in case of a return.

Collimator version 0 (issue #5): fibre connector, focus collar and lens in one printed tube, mounted on the rail of the fibre test jig
(fibre_jig.py) in place of its carriage, so that holograms can be recorded on the bench. Version 1 mounts in the housing.

All dimensions in mm, built by FreeCAD 1.1.4 in headless mode. The axes are the fibre jig's: X is the optical axis (the fibre at small X,
the camera head at large X), Z is up, the optical axis is Z_AX above the underside of the base, and Y points to the left looking along +X.

Three printed parts:

  body    tube with the lens cell at the front and a flange with three nut pockets at the rear (the screws and nuts sit in lugs, not in a full
          circle; every nut pocket is a hexagon with a slot to the outside, so that a nut cannot turn); a channel block under the lens end rides the
          jig's rail and is locked by two M3 screws that land in the rail's existing dimples. The lens (lens 2, coated) sits with its flat
          face on a seat. The tube is solid and has three cross holes, so that no air is trapped between the fibre and the lens.
  collar  (print with its rear face on the bed) plate holding the FC/APC connector in a keyed seat, yawed so that the beam leaves along
          the axis, with a hollow spigot that slides in the tube. The collar is moved along the axis by three M3 screws, 120 degrees apart: the head of
          each is held in a slot in the collar (recessed behind a thin skin, driver access through a hole in the skin) and its thread
          runs in an M3 nut in the tube's flange, so turning the screws moves the collar both ways, 0.5 mm a turn. Tightening all three
          equally leaves it fixed.
  ring    (print with its front face on the bed) retaining ring: a 45 degree chamfer on its inner edge bears on the curved face of the
          lens near its rim, which centres the lens and holds it; three M3 screws, their heads recessed in the ring, thread into nuts in
          slots in the cell. The ring stands about 1 mm off the cell and is tightened until the lens is held.

Hardware: 6 x M3 x 10 truss screw (3 ring, 3 collar), 2 x M3 x 8 truss screw (rail locks), 8 x M3 nut. The kit that the jig uses.
The lock screws cannot be recessed: their tips must reach the rail, so with an M3 x 8 the head stands proud of the block wall.

Set-up: the block is placed on the rail where the two lock screws meet a pair of dimples in the rail: the ring is then about 8.5, 13.5,
18.5 or 23.5 mm from the sensor (the dimples for 5, 10, 15 and 20 mm of the carriage). Distance between the connector's fibre tip and the
lens's flat face: FIBRE_TO_FLAT (focal-length jig, lens 2); the collar moves it by +-1.5 mm.

Run:  flatpak run --filesystem=<repo> --env=COLL_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD collimator_v0.py
Writes collimator_v0_front_ring.FCStd and one STL per part into ../../exports/stl/collimator/ (plus print-oriented copies in print/).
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
LOCK_X_FROM_REAR = 8.0            # the jig's carriage has its lock screws 8 mm from its rear face
BLOCK_REAR_OFFSET = 5.0           # here the block's rear face is 5 mm behind the lock screws (3 mm of block behind the nut slot)
JIG_DIMPLE_X0 = XS - 3.47 - 14.0  # the jig's dimple for a carriage distance d is at x = JIG_DIMPLE_X0 - d
D_NOMINAL = 10                    # the dimple pair the block is built for (the others are 5 mm steps)

# ---- M3 hardware ------------------------------------------------------------------------------------------------------------
M3_CLEAR, M3_NUT_AF, M3_NUT_T = 3.2, 5.8, 2.6
NUT_POCKET_CLEAR = 0.10           # a nut pocket is a hexagon of this much more across the flats, so a nut cannot turn in it
LUG_W = M3_NUT_AF + NUT_POCKET_CLEAR + 4.5   # tangential width of a lug: the nut pocket and 2.25 mm of wall each side
LUG_OUT = 3.9                     # a lug reaches this far beyond the screw axis
LUG_R_OUT, LUG_R_IN = 2.0, 2.5    # radii of the lug's outer corners and of the fillets where a lug meets its core
HEAD_D, HEAD_H = 5.7, 1.7         # truss head
CB_D, CB_DEPTH = 6.4, 2.2         # counterbore for a recessed head
NUT_WALL = 1.6
CORNER = M3_NUT_AF / math.cos(math.radians(30.0))

# ---- lens 2 (measured by Alex, 2026-11-13: outer diameter, centre and edge thickness; flat face towards the fibre) ----------------
LENS = dict(od=25.38, tc=11.4, te=7.65)
FIBRE_TO_FLAT = 38.9              # measured on the focal-length jig, finite-source corrected (#5)
BORE_D = 25.8
WALL = 3.0                        # seat wall
SEAT_R = 10.8                     # clear aperture of the seat
CELL_R = 15.5                     # core of the cell around the lens pocket; the ring screws and nuts sit in lugs
SCREW_R = 18.0
SCREW_ANGLES = (90.0, 210.0, 330.0)   # degrees from +Y towards +Z
RING_T, RING_R, SPIG_L = 4.0, 15.5, 2.0
CONE_R_MAX, CH = 11.8, 1.2
A_R = CONE_R_MAX - CH
FIT = 0.20
MIN_GAP = 1.0                     # least stand-off of the ring from the cell


def lens_geometry(p):
    r = p["od"] / 2.0
    s = p["tc"] - p["te"]
    R = (r * r + s * s) / (2.0 * s)
    return R, (lambda rho: p["tc"] - (R - math.sqrt(R * R - rho * rho)))


LENS_R, LENS_T = lens_geometry(LENS)
CONTACT_T = LENS_T(CONE_R_MAX)
BORE_DEPTH = math.floor((CONTACT_T + SPIG_L - MIN_GAP) * 10.0) / 10.0

# ---- connector (measured by Alex, 2026-11-13) and its seat ------------------------------------------------------------------
SUPPORT_LEN = 4.0                 # plastic support beyond the nose face
NOSE_D, NOSE_LEN, BODY_D = 5.8, 3.8, 6.8
KEY_W, KEY_LEN, KEY_TOP_R = 2.0, 2.0, 3.4
T_COL = 6.0                       # collar plate thickness
SEAT_DEPTH = 2.0                  # D6.8 counterbore depth
FERRULE_PROTRUDE = SUPPORT_LEN - (T_COL - SEAT_DEPTH - NOSE_LEN)     # tip beyond the collar's front face
TILT_DEG = 3.7                    # the beam leaves 3.7 degrees to the right of the connector axis (looking along the beam): turn the bore left

# ---- tube, collar, adjusters ------------------------------------------------------------------------------------------------
TUBE_R = 12.0
TUBE_BORE_D = 18.3
SPIGOT_D, SPIGOT_BORE_D, SPIGOT_L = 18.0, 14.0, 16.0
FLANGE_L = 9.0
COLLAR_R = 11.5                   # core of the collar around the connector seat and the spigot; the adjuster screws sit in lugs
ADJ_R = 14.0                      # adjuster screws on this radius
ADJ_ANGLES = (90.0, 210.0, 330.0) # three, 120 degrees apart (degrees from +Y towards +Z)
G_NOM, G_RANGE = 2.0, 1.5         # gap between the collar's front face and the tube's rear face: nominal and travel each way
ROOF_T, POCKET_H, THROAT_W, POCKET_W = 1.2, 2.0, 3.5, 6.2
VENT_D, VENT_X = 2.5, (12.0, 18.0, 23.0)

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


def screw_points():
    return [(SCREW_R * math.cos(math.radians(a)), Z_AX + SCREW_R * math.sin(math.radians(a))) for a in SCREW_ANGLES]


def about_axis(shape, angle):
    """Shape built for the position straight above the axis (+Z), turned about the optical axis to the angle (degrees from +Y towards +Z)."""
    shape.rotate(V(0, 0, Z_AX), V(1, 0, 0), angle - 90.0)
    return shape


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
    """Round core with three lugs, edges rounded."""
    s = cyl_x(x0, x1, 0, Z_AX, core_r)
    for a in angles:
        s = s.fuse(lug(x0, x1, a, core_r - 3.0, r_out))
    return round_edges(s.removeSplitter(), x0, x1, core_r)


def nut_pocket(x0, x1, angle, r_c, r_out):
    """Pocket for an M3 nut with its axis at radius r_c: a hexagon (flats across the pocket's sides, corners along the radius) at r_c, and a
    slot of the same width from there outwards to r_out, so the nut slides in along the radius and cannot turn once at the end."""
    af = M3_NUT_AF + NUT_POCKET_CLEAR
    rc = af / math.sqrt(3.0)
    pts = [V(x0, rc * math.cos(math.radians(90 + 60 * i)), Z_AX + r_c + rc * math.sin(math.radians(90 + 60 * i))) for i in range(6)]
    pts.append(pts[0])
    hexa = Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))
    slot = box(x0, x1, -af / 2.0, af / 2.0, Z_AX + r_c, Z_AX + r_out)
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
X_BLOCK_REAR = X_LOCK - BLOCK_REAR_OFFSET            # the block starts a little behind the lock screws (the jig's carriage: 8 mm)
X_FRONT = X_LOCK - LOCK_X_FROM_REAR + BLOCK_L         # the ring's front face (where the jig carriage's front face would be)
X_FLANGE_IN = X_FRONT - RING_T                        # ring flange inner face
X_SEAT = X_FLANGE_IN - SPIG_L - CONTACT_T             # the lens's flat face on the seat
X_CELL_FRONT = X_SEAT + BORE_DEPTH
X_BLOCK_FRONT = X_CELL_FRONT                          # the block ends flush with the front of the body
X_TIP = X_SEAT - FIBRE_TO_FLAT
X_PLATE_FRONT = X_TIP - FERRULE_PROTRUDE              # collar front face (nominal position)
X_COL_REAR = X_PLATE_FRONT - T_COL
X_TUBE_REAR = X_PLATE_FRONT + G_NOM
X_TUBE_BORE_END = X_SEAT - WALL                       # rear face of the seat wall: the bore ends here

# ---- parts ------------------------------------------------------------------------------------------------------------------


def make_body():
    s = cyl_x(X_TUBE_REAR, X_TUBE_BORE_END + 0.1, 0, Z_AX, TUBE_R)
    s = s.fuse(plate(X_TUBE_REAR, X_TUBE_REAR + FLANGE_L, TUBE_R, ADJ_ANGLES, ADJ_R + LUG_OUT))       # rear flange: three lugs
    s = s.fuse(plate(X_TUBE_BORE_END, X_CELL_FRONT, CELL_R, SCREW_ANGLES, SCREW_R + LUG_OUT))         # cell: three lugs
    s = s.fuse(box(X_BLOCK_REAR, X_BLOCK_FRONT, -BLOCK_W / 2, BLOCK_W / 2, BASE_T, BODY_TOP))
    s = s.fuse(box(X_BLOCK_REAR, X_BLOCK_FRONT, -TUBE_R, TUBE_R, BODY_TOP - 0.1, Z_AX))                      # web from the block up to the tube, tangent to it, the whole length of the block
    s = s.fuse(box(X_TUBE_BORE_END, X_BLOCK_FRONT, -BLOCK_W / 2, BLOCK_W / 2, BODY_TOP - 0.1, Z_AX - 6.0))   # under the cell: the block's full width, so no sliver is left beside the lugs
    s = channel(s, X_BLOCK_REAR, X_BLOCK_FRONT)
    s = lock_screws(s, X_LOCK, (BASE_T + Z_RAIL_TOP) / 2.0)
    s = s.cut(cyl_x(X_TUBE_REAR - 0.1, X_TUBE_BORE_END + 0.1, 0, Z_AX, TUBE_BORE_D / 2.0))        # bore for the collar's spigot and the beam
    s = s.cut(cyl_x(X_TUBE_BORE_END - 0.1, X_SEAT + 0.1, 0, Z_AX, SEAT_R))                         # clear aperture through the seat wall
    s = s.cut(cyl_x(X_SEAT - 0.1, X_CELL_FRONT + 0.1, 0, Z_AX, BORE_D / 2.0))                       # lens pocket
    for (y, z) in screw_points():                                                                    # ring screws: holes and nut pockets
        s = s.cut(cyl_x(X_TUBE_BORE_END - 0.1, X_CELL_FRONT + 0.1, y, z, M3_CLEAR / 2.0))                  # through the cell
    for a in SCREW_ANGLES:
        s = s.cut(nut_pocket(X_CELL_FRONT - NUT_WALL - M3_NUT_T, X_CELL_FRONT - NUT_WALL, a, SCREW_R, SCREW_R + LUG_OUT + 1.0))
    for a in ADJ_ANGLES:                                                                             # adjuster nuts in the flange lugs
        y, z = ADJ_R * math.cos(math.radians(a)), Z_AX + ADJ_R * math.sin(math.radians(a))
        s = s.cut(cyl_x(X_TUBE_REAR - 0.1, X_TUBE_REAR + FLANGE_L + 0.1, y, z, M3_CLEAR / 2.0))         # through the flange
        s = s.cut(nut_pocket(X_TUBE_REAR + NUT_WALL, X_TUBE_REAR + NUT_WALL + M3_NUT_T, a, ADJ_R, ADJ_R + LUG_OUT + 1.0))
    for x in VENT_X:                                                                                 # air path from the cone to the outside
        s = s.cut(cyl_z(Z_AX, Z_AX + TUBE_R + 1.0, x, 0, VENT_D))
    return s


def make_ring():
    u = X_FLANGE_IN
    spig_r = (BORE_D - FIT) / 2.0
    s = revolve_x([(u + RING_T, A_R), (u + RING_T, RING_R), (u, RING_R), (u, spig_r), (u - SPIG_L, spig_r),
                   (u - SPIG_L, CONE_R_MAX), (u - SPIG_L + CH, A_R)])
    s.translate(V(0, 0, Z_AX))
    fl = plate(u, u + RING_T, RING_R, SCREW_ANGLES, SCREW_R + LUG_OUT).cut(cyl_x(u - 0.1, u + RING_T + 0.1, 0, Z_AX, A_R))
    s = s.fuse(fl)
    for (y, z) in screw_points():
        s = s.cut(cyl_x(u - 0.1, u + RING_T + 0.1, y, z, M3_CLEAR / 2.0))
        s = s.cut(cyl_x(u + RING_T - CB_DEPTH, u + RING_T + 0.1, y, z, CB_D / 2.0))       # recessed head
    return s


def make_collar():
    x0, x1 = X_COL_REAR, X_PLATE_FRONT
    s = plate(x0, x1, COLLAR_R, ADJ_ANGLES, ADJ_R + LUG_OUT)                                           # core and three lugs for the adjusters
    s = s.fuse(cyl_x(x1 - 0.1, x1 + SPIGOT_L, 0, Z_AX, SPIGOT_D / 2.0))
    s = s.cut(cyl_x(x1, x1 + SPIGOT_L + 0.1, 0, Z_AX, SPIGOT_BORE_D / 2.0))
    # connector seat: D6.8 counterbore from the rear face, D5.8 nose bore through, keyway on top; the whole bore is turned about the fibre
    # tip, and runs well past both faces so that the turned end caps leave no skin across the bore
    bore = cyl_x(x0 - 2.0, x0 + SEAT_DEPTH, 0, Z_AX, (BODY_D + FIT) / 2.0)
    bore = bore.fuse(cyl_x(x0 + SEAT_DEPTH - 0.1, x1 + 2.0, 0, Z_AX, (NOSE_D + FIT) / 2.0))
    bore = bore.fuse(box(x0 + SEAT_DEPTH - 0.1, x0 + SEAT_DEPTH + KEY_LEN + 0.2, -(KEY_W + FIT) / 2, (KEY_W + FIT) / 2, Z_AX, Z_AX + KEY_TOP_R + 0.1))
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
    parts = {"body": make_body(), "collar": make_collar(), "ring": make_ring()}
    lens = make_lens()
    doc = FreeCAD.newDocument("collimator_v0_front_ring")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-7s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "collimator_v0_front_ring_%s.stl" % name))
    doc.recompute()
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    # print orientations: body and collar rear face down (-90 about Y: smaller x lower), ring front face down (+90)
    rotations = {"body": -90.0, "collar": -90.0, "ring": 90.0}
    for name, angle in rotations.items():
        sh = parts[name].copy()
        sh.rotate(V(0, 0, 0), V(0, 1, 0), angle)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "collimator_v0_front_ring_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-7s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "collimator_v0_front_ring.FCStd"))

    print("\nlayout (x in the jig's frame): lens flat face %.2f, ring front %.2f (%.2f mm from the sensor), block front %.2f, fibre tip %.2f, "
          "collar front %.2f, tube rear %.2f" % (X_SEAT, X_FRONT, XS - X_FRONT, X_BLOCK_FRONT, X_TIP, X_PLATE_FRONT, X_TUBE_REAR))
    print("lock screw axis x = %.2f; jig dimples at %s" % (X_LOCK, ", ".join("d=%d: %.2f" % (d, JIG_DIMPLE_X0 - d) for d in range(5, 35, 5))))
    print("lens: sphere radius %.2f mm, thickness at the chamfer contact %.2f mm; ring stands off the cell by %.2f mm" % (
        LENS_R, CONTACT_T, X_FLANGE_IN - X_CELL_FRONT))
    for g in (G_NOM - G_RANGE, G_NOM, G_NOM + G_RANGE):
        # gap g = tube rear face minus collar front face; the screw head sits against the throat shoulder, 2.8 mm in front of the collar's rear face
        past_near = 10.0 - (T_COL - ROOF_T - POCKET_H) - g - NUT_WALL
        print("adjuster at gap %.1f mm (collar %+.1f mm from nominal): M3 x 10 tip %.2f mm past the nut's near face (nut %.1f thick; %.2f mm beyond "
              "its far face; hole through)" % (g, G_NOM - g, past_near, M3_NUT_T, past_near - M3_NUT_T))
    print("ring screws (M3 x 10, head recessed %.1f): tip %.1f mm past the nut's far face (hole through)" % (
        CB_DEPTH, 10.0 - (RING_T - CB_DEPTH) - (X_FLANGE_IN - X_CELL_FRONT) - NUT_WALL - M3_NUT_T))
    body, collar, ring = parts["body"], parts["collar"], parts["ring"]
    print("overlaps (mm3, 0 = clear): body/ring %.3f  body/lens %.3f  ring/lens %.3f  collar/body %.3f  collar/lens %.3f" % (
        overlap(body, ring), overlap(body, lens), overlap(ring, lens), overlap(collar, body), overlap(collar, lens)))
    for g in (G_NOM - G_RANGE, G_NOM + G_RANGE):
        c = collar.copy()
        c.translate(V(g - G_NOM, 0, 0))
        print("   collar at gap %.1f: collar/body %.3f" % (g, overlap(c, body)))
    c0 = collar.copy()
    c0.translate(V(-G_NOM, 0, 0))
    print("   collar touching the tube: collar/body %.3f" % overlap(c0, body))
    if os.path.exists(JIG_FILE):
        jig = FreeCAD.openDocument(JIG_FILE)
        js = {o.Name: o.Shape for o in jig.Objects if hasattr(o, "Shape") and o.Shape.Solids and not o.Name.endswith("_print")}
        for shift_d in (0, 5, -5, -10):                 # block moved to the dimples for D_NOMINAL - shift... (x grows towards the sensor)
            tr = V(shift_d, 0, 0)
            res = []
            for nm, shp in (("base", js["base"]), ("head_camera", js["head_camera"])):
                tot = 0.0
                for p in (body, ring, collar):
                    q = p.copy()
                    q.translate(tr)
                    tot += overlap(q, shp)
                lq = lens.copy()
                lq.translate(tr)
                tot += overlap(lq, shp)
                res.append("%s %.3f" % (nm, tot))
            print("block moved by %+d mm (ring %.1f mm from the sensor): overlap with the jig: %s" % (shift_d, XS - X_FRONT - shift_d, "; ".join(res)))
    # nuts in their pockets: an M3 nut (across flats M3_NUT_AF) fits with no overlap, and turned by a few degrees it hits the walls
    def nut(x0, a, r_c):
        af = M3_NUT_AF
        rc = af / math.sqrt(3.0)
        pts = [V(x0, rc * math.cos(math.radians(90 + 60 * i)), Z_AX + r_c + rc * math.sin(math.radians(90 + 60 * i))) for i in range(6)]
        pts.append(pts[0])
        n = Part.Face(Part.makePolygon(pts)).extrude(V(M3_NUT_T, 0, 0))
        n = n.cut(cyl_x(x0 - 0.1, x0 + M3_NUT_T + 0.1, 0, Z_AX + r_c, 1.5))
        return n
    for label, x0, r_c, angles in (("adjuster", X_TUBE_REAR + NUT_WALL, ADJ_R, ADJ_ANGLES),
                                   ("ring", X_CELL_FRONT - NUT_WALL - M3_NUT_T, SCREW_R, SCREW_ANGLES)):
        res = []
        for turn in (0.0, 1.0, 2.0, 4.0):
            tot = 0.0
            for a in angles:
                n = nut(x0, 0, r_c)
                n.rotate(V(x0, 0, Z_AX + r_c), V(1, 0, 0), turn)
                tot += overlap(about_axis(n, a), body)
            res.append("%.0f deg: %.3f" % (turn, tot))
        print("%s nuts in their pockets, overlap with the body when turned (mm3): %s" % (label, "; ".join(res)))
    # screws: shank (D3) from the adjuster head slot to the nut, and the ring screws, against the parts they pass
    adj_bad, ring_bad = 0.0, 0.0
    for a in ADJ_ANGLES:
        sh = about_axis(cyl_x(X_COL_REAR + ROOF_T + POCKET_H - HEAD_H, X_COL_REAR + ROOF_T + POCKET_H - HEAD_H + 10.0, 0, Z_AX + ADJ_R, 1.5), a)
        adj_bad += overlap(sh, body) + overlap(sh, collar)
    for (y, z) in screw_points():
        sh = cyl_x(X_FLANGE_IN + RING_T - CB_DEPTH, X_FLANGE_IN + RING_T - CB_DEPTH + 10.0, y, z, 1.5)
        ring_bad += overlap(sh, ring) + overlap(sh, body)
    print("screw shanks (D3) against the parts they pass: adjusters %.3f, ring %.3f mm3 (0 = clear)" % (adj_bad, ring_bad))
    conn = make_connector()
    print("connector envelope vs collar: %.4f mm3 (0 = the bore is clear)" % overlap(conn, collar))
    bb = body.fuse(ring).fuse(collar).BoundBox
    print("assembled (without the jig) %.1f x %.1f x %.1f mm, x from %.1f to %.1f" % (bb.XLength, bb.YLength, bb.ZLength, bb.XMin, bb.XMax))


main()
