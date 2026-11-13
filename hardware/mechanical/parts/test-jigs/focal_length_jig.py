# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Bench jig for measuring a plano-convex lens's focal length with a screen on a rail, and for trying out how the lens is held
(issue #5). Light from a distant source enters the curved face; the flat face sits on a seat; a white screen slides along the
rail to the sharpest spot. The distance from the seat plane (the flat face) to the screen is the distance at which a fibre end
collimates, because the fibre will sit on the flat side in the final mount.

Printed parts (white PLA; all dimensions in mm, built by FreeCAD 1.1.4 in headless mode; X is the optical axis, light travels
towards +X, X = 0 is the seat plane, Z is up):

  base      plate with a rail along X, a stop block at the front end for the lens cell, and a scale on the rail top.
  cell      (print with its back face, the one towards the screen, flat on the bed so the seat comes out flat) cylinder with the lens pocket
            (bore, seat 3.0 mm thick, clear aperture) and three radial slots for M3 nuts, cut from the outside to a plane 1.6 mm behind
            the front face (the nuts slide in from the side, so the face the ring clamps against stays flat and the nuts cannot fall out
            while the ring is off); a channel block under it slides on the rail against the stop and locks with two M3 screws like
            the carriage.
  ring      (print with its front face down) retaining ring: a short spigot locates in the bore and a 45 degree chamfer on its inner
            edge bears on the lens's curved face near its rim, which pushes the lens towards the axis; no rubber. Three M3 screws pass
            through it into M3 nuts in the cell's radial slots. There is no hard stop: the ring stands off the cell by about 1 to 2 mm
            (printed in the output below for each lens) and is tightened until the lens is held.
  carriage  (print with its front face, the white screen, flat on the bed) screen plate whose front face is flush with the front of the
            channel block that slides on the rail; locks with M3 screws.
  stops     two thin discs (9 mm and 14 mm holes) that lie under the ring's screw heads in front of the ring, to limit the beam to the
            working aperture; optional.

Hardware: 3 x M3 x 12 screw + 3 x M3 nut (ring); 4 x M3 x 8 screw + 4 x M3 nut (cell and carriage locks, two each).

Measuring with calipers: d = X of the screen face = g + 3.0 mm, where g is the gap read with the inside jaws between the back face of the
cell and the screen face (the seat wall is WALL = 3.0 mm; print the cell, measure the actual wall with the depth rod once from the seat
to the back face and use that number). The rail ticks (every 5 mm; longer at 10 and 50 mm) are for a rough reading only.
For a source at finite distance u (measured from the lens), the sharpest spot is about f^2/u beyond the focal point: subtract it.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD focal_length_jig.py
Writes focal_length_jig.FCStd (all parts) and one STL per part into ../../exports/stl/test-jigs/ (plus print-oriented copies in print/).
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))

# ---- lenses (measured by Alex, 2026-11-13: outer diameter, centre thickness, edge thickness; one flat face) ----------------
LENSES = {"lens1": dict(od=25.0, tc=9.8, te=7.3), "lens2": dict(od=25.38, tc=11.4, te=7.65)}

# ---- lens cell and retaining ring -------------------------------------------------------------------------------------------
FIT = 0.20                        # diametral clearance for printed bores (adjust after a test print)
BORE_D = 25.8                     # lens pocket; the larger lens plus 0.4 mm
WALL = 3.0                        # seat wall thickness: the seat (x = 0) to the cell's back face
SEAT_R = 10.8                     # clear aperture of the seat
CELL_R = 22.5                     # cell cylinder radius
Z_AX = 36.0                       # optical axis height above the underside of the base
SCREW_R = 18.0                    # M3 screw circle radius
SCREW_ANGLES = (90.0, 210.0, 330.0)   # degrees from +Y towards +Z
M3_CLEAR, M3_NUT_AF, M3_NUT_T = 3.2, 5.8, 2.6
NUT_WALL = 1.6                    # material between the cell's front face and each nut slot
RING_T, RING_R = 4.0, 21.0        # ring flange thickness and outer radius
SPIG_L = 2.0                      # spigot length
CONE_R_MAX = 11.8                 # radius of the chamfer's outer edge, where it meets the lens (inside the lens rim)
CH = 1.2                          # 45 degree chamfer: axial length = radial depth
A_R = CONE_R_MAX - CH             # aperture radius of the ring
SPIG_OD = BORE_D - FIT
MIN_GAP = 1.0                     # least stand-off of the ring from the cell's front face, for the lens that sits lowest
STOP_T = 1.0
STOP_HOLES = (9.0, 14.0)


def lens_geometry(p):
    """Sphere radius of the curved face and the thickness at radius rho (flat face at x = 0, curved apex at x = -tc)."""
    r = p["od"] / 2.0
    s = p["tc"] - p["te"]
    R = (r * r + s * s) / (2.0 * s)
    return R, (lambda rho: p["tc"] - (R - math.sqrt(R * R - rho * rho)))


LGEO = {k: lens_geometry(p) for k, p in LENSES.items()}
CONTACT_T = {k: LGEO[k][1](CONE_R_MAX) for k in LENSES}                 # lens thickness at the chamfer's contact radius
BORE_DEPTH = math.floor((min(SPIG_L + t for t in CONTACT_T.values()) - MIN_GAP) * 10.0) / 10.0

# ---- rail, base, carriage ---------------------------------------------------------------------------------------------------
BASE_T = 5.0
BASE_W = 40.0
RAIL_W, RAIL_H = 14.0, 7.0
Z_RAIL_TOP = BASE_T + RAIL_H
CLEAR = 0.25                      # clearance each side of the rail inside the channel blocks
D_MIN, D_MAX = 10.0, 100.0       # scale range (the screen face's distance from the seat plane); longest focal length measurable about 100 mm
CAR_L, CAR_W = 22.0, 28.0
PLATE_T = 4.0                     # screen plate thickness; its front face is flush with the front of the channel block
PLATE_TOP = Z_AX + 15.0
BODY_TOP = Z_RAIL_TOP + 5.0
CELL_BLOCK_TOP = 24.0
X_END = D_MAX + CAR_L + 4.0       # end of the rail
STOP_BLOCK_L, STOP_BLOCK_TOP = 4.0, 9.0   # in front of the rail's end; below the ring, which starts at z = Z_AX - RING_R

# ---- helpers ------------------------------------------------------------------------------------------------------------------


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_y(y0, y1, x, z, d):
    return Part.makeCylinder(d / 2.0, y1 - y0, V(x, y0, z), V(0, 1, 0))


def yz_prism(x0, x1, pts):
    poly = [V(x0, y, z) for (y, z) in pts]
    poly.append(poly[0])
    return Part.Face(Part.makePolygon(poly)).extrude(V(x1 - x0, 0, 0))


def nut_slot(xf, angle):
    """Radial slot for an M3 nut at the screw position at the given angle: its flats lie across the slot, its inner end is just beyond the
    nut's corners, and it opens through the cell's outer surface; NUT_WALL behind the front face (x = xf)."""
    corner = M3_NUT_AF / math.cos(math.radians(30.0))
    w = M3_NUT_AF + 0.2
    slot = box(xf + NUT_WALL, xf + NUT_WALL + M3_NUT_T, -w / 2.0, w / 2.0, Z_AX + SCREW_R - corner / 2.0 - 0.1, Z_AX + CELL_R + 1.0)
    slot.rotate(V(0, 0, Z_AX), V(1, 0, 0), angle - 90.0)
    return slot


def screw_points(zc):
    return [(SCREW_R * math.cos(math.radians(a)), zc + SCREW_R * math.sin(math.radians(a))) for a in SCREW_ANGLES]


def revolve_x(pts):
    """Solid of revolution about the X axis from (x, r) points."""
    poly = [V(x, r, 0) for (x, r) in pts]
    poly.append(poly[0])
    return Part.Face(Part.makePolygon(poly)).revolve(V(0, 0, 0), V(1, 0, 0), 360)


def lock_screws(s, xl, zl):
    """M3 lock screws for a channel block: the screw from outside passes through the wall and threads through a nut held in a slot on the
    inner face of the wall (the nut is inserted from below with the block off the rail); its tip bears on the rail."""
    y_in = RAIL_W / 2 + CLEAR
    slot_w = M3_NUT_AF + 0.2
    corner = M3_NUT_AF / math.cos(math.radians(30.0))
    for sgn in (1, -1):
        ya, yb = (y_in - 0.1, CAR_W / 2 + 0.1) if sgn > 0 else (-CAR_W / 2 - 0.1, -y_in + 0.1)
        s = s.cut(cyl_y(ya, yb, xl, zl, M3_CLEAR))
        na, nb = (y_in - 0.1, y_in + M3_NUT_T) if sgn > 0 else (-y_in - M3_NUT_T, -y_in + 0.1)
        s = s.cut(box(xl - slot_w / 2, xl + slot_w / 2, na, nb, BASE_T - 0.1, zl + corner / 2 + 0.1))
    return s


def channel(s, x0, x1):
    return s.cut(box(x0 - 0.1, x1 + 0.1, -RAIL_W / 2 - CLEAR, RAIL_W / 2 + CLEAR, BASE_T - 0.1, Z_RAIL_TOP + CLEAR))

# ---- parts --------------------------------------------------------------------------------------------------------------------


def make_base():
    x0 = -BORE_DEPTH - STOP_BLOCK_L - 2.0
    s = box(x0, X_END, -BASE_W / 2, BASE_W / 2, 0, BASE_T)
    s = s.fuse(box(-BORE_DEPTH, X_END, -RAIL_W / 2, RAIL_W / 2, BASE_T, Z_RAIL_TOP))
    s = s.fuse(box(-BORE_DEPTH - STOP_BLOCK_L, -BORE_DEPTH, -CAR_W / 2, CAR_W / 2, BASE_T, STOP_BLOCK_TOP))
    for d in range(int(D_MIN), int(D_MAX) + 1, 5):          # scale: the tick for d is where the carriage's front face sits
        half = RAIL_W / 2 if d % 50 == 0 else (RAIL_W / 3 if d % 10 == 0 else RAIL_W / 6)
        s = s.cut(box(d - 0.2, d + 0.2, -half, half, Z_RAIL_TOP - 0.4, Z_RAIL_TOP + 0.1))
    return s


def make_cell():
    xf, xb = -BORE_DEPTH, WALL
    s = cyl_x(xf, xb, 0, Z_AX, CELL_R)
    blk = box(xf, xb, -CAR_W / 2, CAR_W / 2, BASE_T, CELL_BLOCK_TOP)
    s = s.fuse(blk)
    s = channel(s, xf, xb)
    s = lock_screws(s, (xf + xb) / 2.0, (BASE_T + Z_RAIL_TOP) / 2.0)
    s = s.cut(cyl_x(xf - 0.1, 0.0, 0, Z_AX, BORE_D / 2.0))            # lens pocket
    s = s.cut(cyl_x(-0.1, xb + 0.1, 0, Z_AX, SEAT_R))                  # clear aperture through the seat wall
    for (y, z) in screw_points(Z_AX):
        s = s.cut(cyl_x(xf - 0.1, xb + 0.1, y, z, M3_CLEAR / 2.0))      # through hole: the screw tip passes the nut
    for a in SCREW_ANGLES:
        s = s.cut(nut_slot(xf, a))
    return s


def make_ring(x_flange=0.0):
    """The ring in place: flange inner face at x_flange, spigot towards +x."""
    u = x_flange
    s = revolve_x([(u - RING_T, A_R), (u - RING_T, RING_R), (u, RING_R), (u, SPIG_OD / 2.0), (u + SPIG_L, SPIG_OD / 2.0),
                   (u + SPIG_L, CONE_R_MAX), (u + SPIG_L - CH, A_R)])
    s.translate(V(0, 0, Z_AX))
    for (y, z) in screw_points(Z_AX):
        s = s.cut(cyl_x(u - RING_T - 0.1, u + 0.1, y, z, M3_CLEAR / 2.0))
    return s


def make_carriage():
    """Channel block on the rail with the screen plate; the front face (x = 0 here) is one plane across plate and block."""
    s = box(0, CAR_L, -CAR_W / 2, CAR_W / 2, BASE_T, BODY_TOP)
    s = s.fuse(box(0, PLATE_T, -CAR_W / 2, CAR_W / 2, BASE_T, PLATE_TOP))
    s = channel(s, 0, CAR_L)
    return lock_screws(s, PLATE_T + (CAR_L - PLATE_T) / 2.0, (BASE_T + Z_RAIL_TOP) / 2.0)


def make_stops():
    out = None
    for i, hd in enumerate(STOP_HOLES):
        yc = (i - 0.5) * (2 * RING_R + 6.0)
        disc = Part.makeCylinder(RING_R, STOP_T, V(0, yc, Z_AX), V(1, 0, 0))
        disc = disc.cut(Part.makeCylinder(hd / 2.0, STOP_T + 0.2, V(-0.1, yc, Z_AX), V(1, 0, 0)))
        for (y, z) in screw_points(Z_AX):
            disc = disc.cut(Part.makeCylinder(M3_CLEAR / 2.0, STOP_T + 0.2, V(-0.1, yc + y, z), V(1, 0, 0)))
        out = disc if out is None else out.fuse(disc)
    return out


def make_lens(key):
    p = LENSES[key]
    R = LGEO[key][0]
    cyl = Part.makeCylinder(p["od"] / 2.0, p["tc"], V(-p["tc"], 0, Z_AX), V(1, 0, 0))
    return cyl.common(Part.makeSphere(R, V(-p["tc"] + R, 0, Z_AX)))

# ---- build, check, save, export -----------------------------------------------------------------------------------------------


def main():
    x_flange = {k: -CONTACT_T[k] - SPIG_L for k in LENSES}        # ring position when its chamfer edge touches each lens
    gap = {k: -x_flange[k] - BORE_DEPTH for k in LENSES}
    x_cell0 = 0.0
    parts = {"base": make_base(), "cell": make_cell(), "ring": make_ring(x_flange["lens1"]), "carriage": make_carriage(),
             "stops": make_stops()}
    # carriage as printed has its front face at x = 0; place the built copy at its closest position (front against the cell's back face)
    parts["carriage"].translate(V(WALL, 0, 0))
    doc = FreeCAD.newDocument("focal_length_jig")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-9s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "focal_jig_%s.stl" % name))
    doc.recompute()
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    # print orientations: cell back face down (+90 about Y: larger X lower), ring and screen carriage front face down, discs flat (-90)
    rotations = {"base": 0.0, "cell": 90.0, "ring": -90.0, "carriage": -90.0, "stops": -90.0}
    for name, angle in rotations.items():
        sh = parts[name].copy()
        if angle:
            sh.rotate(V(0, 0, 0), V(0, 1, 0), angle)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "focal_jig_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-9s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "focal_length_jig.FCStd"))

    print("\nlens pocket: bore depth %.1f mm, bore %.1f mm, spigot OD %.1f mm; chamfer edge radius %.1f mm, aperture %.1f mm" % (
        BORE_DEPTH, BORE_D, SPIG_OD, CONE_R_MAX, 2 * A_R))
    bore_cyl = cyl_x(-BORE_DEPTH - 1.0, 0.0, 0, Z_AX, BORE_D / 2.0)
    print("nut slots: %.1f mm behind the front face, %.1f mm thick; wall left to the bore: %.2f mm; slots cut into the bore: %.3f mm3" % (
        NUT_WALL, M3_NUT_T, SCREW_R - M3_NUT_AF / math.cos(math.radians(30.0)) / 2.0 - 0.1 - BORE_D / 2.0,
        sum(nut_slot(-BORE_DEPTH, a).common(bore_cyl).Volume for a in SCREW_ANGLES)))
    for k in LENSES:
        reach = RING_T + (-x_flange[k] - BORE_DEPTH) + STOP_T + NUT_WALL + (M3_NUT_T - 0.2)
        print("ring screw M3 x 12 on %s (with a stop disc): reaches the nut's far face at %.1f mm, tip beyond it %.1f mm" % (k, reach, 12.0 - reach))
    for k, p in LENSES.items():
        R, thick = LGEO[k]
        lens = make_lens(k)
        ring = make_ring(x_flange[k])
        cell = parts["cell"]
        tan_c = CONE_R_MAX / math.sqrt(R * R - CONE_R_MAX ** 2)
        apex_clear = (x_flange[k] - RING_T) - (-p["tc"])
        print("%s: sphere R %.1f mm; thickness at contact radius %.2f mm; ring stands off the cell by %.2f mm; "
              "radial slack %.2f mm; lateral/axial force ratio at contact %.2f; apex %.1f mm behind the ring's front face" % (
                  k, R, CONTACT_T[k], gap[k], (BORE_D - p["od"]) / 2.0, tan_c, -apex_clear))
        print("   overlap volumes: ring/lens %.3f, ring/cell %.3f, lens/cell %.3f mm3 (0 = clear; ring/lens ~0 means touching only at the edge)" % (
            ring.common(lens).Volume, ring.common(cell).Volume, lens.common(cell).Volume))
        assert gap[k] >= MIN_GAP - 1e-6, k
    car = parts["carriage"]
    base = parts["base"]
    for name, a, b in (("carriage vs cell", car, parts["cell"]), ("carriage vs base", car, base), ("cell vs base", parts["cell"], base),
                       ("ring vs base", parts["ring"], base), ("stops vs ring", parts["stops"], parts["ring"])):
        print("%-17s overlap volume %.3f mm3" % (name, a.common(b).Volume))
    bb = base.fuse(parts["cell"]).fuse(parts["ring"]).fuse(car).BoundBox
    print("assembled %.1f x %.1f x %.1f mm; scale %d to %d mm; the cell's front face sits %.1f mm in front of the seat plane" % (
        bb.XLength, bb.YLength, bb.ZLength, D_MIN, D_MAX, BORE_DEPTH))
    print("lock screws (M3 x 8) protrude %.2f mm past the wall; the rail face is %.2f mm away" % (
        8.0 - (CAR_W / 2 - (RAIL_W / 2 + CLEAR)), CLEAR))


main()
