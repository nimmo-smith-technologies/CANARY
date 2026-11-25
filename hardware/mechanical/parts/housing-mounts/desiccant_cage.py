# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Desiccant cage (issue #21), version 2: a vented, two-part, snap-together cage that holds loose desiccant beads against the tube wall in BOTH housings (the laser frame's rails and the camera frame's ledges), in place of the
sachets that split open. One shape, so one print serves both. It slides in and out along the frame on a fin down each side (the frame has a groove for each), from the rear of the housing.

Shape (cross-section, the same all along X): a segment of the tube: the outer face an arc of radius 24.4 (against the wall), the inner face FLAT (at 15.0 from the axis), the sides along two rays 32.5 degrees from the centre line.
  base  a CUP: the outer plate (0.8) with its two side walls (1.4), a low end wall at end A (X = 0, 3 mm: its top face is the lid's outer face level) and a full end wall at end B. The side walls carry a groove each (0.1 clear) for the lid; above it a lip (0.5)
        holds the lid in. A fin (1.2 thick, about 2.2 proud) runs along each side wall's outer face. End B is open: the lid's cap closes it. No roof anywhere, so the base prints standing on end A (X up) without support.
  lid   a flat plate (0.8) that slides into the grooves from end B, flat face (the cage's inner face) down on the bed when printed, with an end cap (2.5 thick, the shape of the cavity) at its trailing end that closes end B.
        A cantilever tongue cut in the lid's leading end carries a bump that drops into a notch in end A's wall and clicks (ramps both ways: pulled out against it, or lifted with a fingernail).
Fill: lay the base outer face down, pour the beads (the cavity is level with the lid's outer face), slide the lid in from end B.
Vents are slots along X (0.6 wide: for the finer desiccant in use; particles below about 0.6 mm would pass) through the outer plate and the lid.

Frame of this file: X is the cage's length (0 to L), the band lies at the BOTTOM (centre angle -90 degrees in Y, Z; Z up: the flat face is at Z = -15.0 and the arc is at the bottom);
place(shape, centre_deg, x0) turns it for the laser frame (centre 90) and puts end A at x0.

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD desiccant_cage.py
Writes desiccant_cage.FCStd and desiccant_cage_base.stl, desiccant_cage_lid.stl (print copies in print/: the base standing on end A, the lid flat) into ../../exports/stl/housing-mounts/, and prints the checks.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MNT_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))

L = 54.0                                   # length (X)
R_O = 24.4                                 # outer radius (the frames are made to 24.5)
HF = 15.0                                  # the flat face's distance from the axis (laser: the cradle's top is at 14.5; camera: the battery's bottom is at 12.3)
A = 33.6                                   # half angle (degrees) of the sides; the frames' rails and ledges end at 34 (0.4 degrees, 0.17 mm at the wall, of side play each side; was 32.5, about 1 mm in all)
PLATE = 0.8
WALL = 1.4
LIP = 0.5
GR_CLEAR = 0.1
GR_DEPTH = 0.7
END_A = 3.0
END_B = 2.5                                # end B's wall (the cap, now part of the base: the base is a cup)
FIN_T_CAP = 1.0                            # the chamfered fins that carry end B's wall when it prints (X up)
LID_END_CLEAR = 0.1
R_CAV = R_O - PLATE                        # the cavity's outer face
FIN_R0, FIN_R1 = 21.4, 22.6                # the fins: radial band
FIN_TIP = 39.4                             # the fins' tips, degrees from the centre line (the frames' grooves end at 34 + 6.25 = 40.25: 0.3 mm of end play at the fin radius)
FIN_P = math.radians(FIN_TIP - A) * 22.0   # how far the fins stand out from the side faces (mm at radius 22)
EYE_L, EYE_T, EYE_Z0, EYE_Z1, EYE_D, EYE_FILLET = 6.6, 3.0, -23.0, -16.0, 3.2, 3.0   # the extraction eye on end B's outer face (end B is the end nearest the open end of the housing: in the laser frame the cage goes in turned round): a plate standing out along X (length, thickness across Y, Z range, hole diameter; the hole runs across Y, its top a teardrop for printing)
SLOT_W, SLOT_L, SLOT_PITCH_X = 0.6, 9.0, 12.0     # slot width: 0.6 mm for the finer desiccant (was 1.4 for beads of 2 mm or more)
LID_SIDE_TRIM = 0.05                        # the lid is this much narrower on each long edge (0.15 mm of play each side with GR_CLEAR; 0.3 was loose, and it did not go into the grooves at 0.1)
GR_V_CLEAR = 0.05                           # the grooves are this much taller than the lid's thickness on each side (0.1 mm of vertical play in all; the grooves' height was PLATE + 0.2)
BUMP_H, BUMP_L, BUMP_RAMP = 0.7, 2.7, 0.9   # the snap bump: how far it stands above the lid's outer face, its base length and its ramps' length; the notch is 0.6 deep and 2.0 long, so the bump rests on the notch's edges and the tongue stays bent
NOTCH_D = 0.6
TONGUE_L, TONGUE_W, SLIT = 11.0, 8.0, 0.6

H_L0 = HF + LIP + GR_CLEAR                 # the lid's inner face (distance from the axis)
H_L1 = H_L0 + PLATE                        # the lid's outer face = the cavity's inner face
CENTRE = -90.0
TA = math.tan(math.radians(A))
CA = math.cos(math.radians(A))


def arc_pts(r, y0, y1, n=14):
    """Points (y, h) on the arc of radius r (below the axis) from side y0 to side y1 (|y| < r)."""
    a0, a1 = math.asin(y0 / r), math.asin(y1 / r)
    return [(r * math.sin(a0 + (a1 - a0) * i / (n - 1)), r * math.cos(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]


def ray_circle_h(c, r):
    """h where the offset ray y = h tan A - c meets the circle of radius r."""
    qa = TA * TA + 1.0
    qb = -2.0 * c * TA
    qc = c * c - r * r
    return (-qb + math.sqrt(qb * qb - 4.0 * qa * qc)) / (2.0 * qa)


def prism(pts, x0, x1):
    w = Part.makePolygon([V(x0, y, -h) for y, h in pts] + [V(x0, pts[0][0], -pts[0][1])])
    return Part.Face(w).extrude(V(x1 - x0, 0, 0))


def region(w, h_top, h_bot=None, r_arc=None):
    """The cross-section inside the side walls (offset w in from the rays), from the plane h = h_top to the plane h = h_bot, or to the arc of radius r_arc if h_bot is None."""
    c = w / CA
    yt = h_top * TA - c
    if h_bot is not None:
        yb = h_bot * TA - c
        return [(-yt, h_top), (yt, h_top), (yb, h_bot), (-yb, h_bot)]
    hr = ray_circle_h(c, r_arc)
    yr = hr * TA - c
    return [(-yt, h_top), (yt, h_top)] + arc_pts(r_arc, yr, -yr)


def envelope(x0, x1):
    return prism(region(0.0, HF, None, R_O), x0, x1)


def radial_box(x0, x1, y, wdt, h0, h1):
    """A box x0..x1 long, wdt wide across (centred on y) between depths h0 and h1 from the axis (straight, along the centre line)."""
    return Part.makeBox(x1 - x0, wdt, h1 - h0, V(x0, y - wdt / 2.0, -h1))


def slot_dir(x0, x1, phi, wdt, r0, r1):
    """A radial slot through the curved plate at angle phi (degrees) from the centre line."""
    b = Part.makeBox(x1 - x0, wdt, r1 - r0, V(x0, -wdt / 2.0, -r1))
    b.rotate(V(0, 0, 0), V(1, 0, 0), -phi)
    return b


def cyl_x(x0, x1, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, 0, 0), V(1, 0, 0))


def wedge(x0, x1, a0, a1):
    n = max(2, int(abs(a1 - a0) / 10) + 2)
    pts = [V(x0, 0, 0)] + [V(x0, 60 * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))), 60 * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)] + [V(x0, 0, 0)]
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def sector(x0, x1, a0, a1, rin, rout):
    return wedge(x0, x1, a0, a1).common(cyl_x(x0 - 1, x1 + 1, rout)).cut(cyl_x(x0 - 1, x1 + 1, rin))


def make_base(eye=True):
    base = envelope(0.0, L)
    base = base.cut(prism(region(WALL, HF - 1.0, None, R_CAV), END_A, L - END_B))           # the cavity, open to the flat side: a cup, closed at both ends (end A low, end B full height)
    base = base.cut(prism(region(WALL, HF - 1.0, H_L1), -1.0, END_A))                       # end A is low: only the lid's zone is open there
    gw = WALL - GR_DEPTH
    base = base.cut(prism(region(gw, H_L0 - GR_V_CLEAR, H_L1 + GR_V_CLEAR), -1.0, L - END_B))   # the lid's grooves (from end A to end B's wall, which stops the lid)
    base = base.cut(radial_box(0.8, 2.8, 0.0, TONGUE_W - 1.4, H_L1 - 0.5, H_L1 + NOTCH_D))   # the snap notch in end A's top face
    lim = L - END_B - (R_CAV + 0.3 - H_L1) * 1.1 - 1.0                                       # the slots stop before the chamfered fins under end B's wall begin
    for k, phi in enumerate([-24.0 + 8.0 * i for i in range(7)]):                             # vents through the outer plate
        iv = []
        for j in range(4):
            x0 = END_A + 3.0 + SLOT_PITCH_X * j + (6.0 if k % 2 else 0.0)
            if x0 + SLOT_L <= lim:
                iv.append((x0, x0 + SLOT_L))
        lo = END_A + 1.5
        if iv and iv[0][0] - 3.0 - lo >= 3.0:                                                 # a shorter slot at each end of the row fills the gap
            iv.insert(0, (lo, min(lo + SLOT_L, iv[0][0] - 3.0)))
        if iv and lim - (iv[-1][1] + 3.0) >= 3.0:
            iv.append((iv[-1][1] + 3.0, min(iv[-1][1] + 3.0 + SLOT_L, lim)))
        for x0, x1 in iv:
            base = base.cut(slot_dir(x0, x1, phi, SLOT_W, R_CAV - 0.1, R_O + 0.1))
    xb = L - END_B
    for y in (-8.0, -4.0, 0.0, 4.0, 8.0):                                                                # chamfered fins under end B's wall (1.1 : 1), from the outer plate to the lid's level: the wall prints without support
        hb = math.sqrt(R_CAV * R_CAV - y * y) + 0.3
        sl = (hb - H_L1) * 1.1
        tri = Part.makePolygon([V(xb - sl, y - FIN_T_CAP / 2.0, -hb), V(xb + 0.1, y - FIN_T_CAP / 2.0, -hb), V(xb + 0.1, y - FIN_T_CAP / 2.0, -H_L1), V(xb - sl, y - FIN_T_CAP / 2.0, -hb)])
        base = base.fuse(Part.Face(tri).extrude(V(0, FIN_T_CAP, 0)).common(envelope(0.0, L)))
    for s in (1, -1):
        a0, a1 = (CENTRE + A - 0.4, CENTRE + FIN_TIP) if s > 0 else (CENTRE - FIN_TIP, CENTRE - A + 0.4)
        base = base.fuse(sector(0.0, L, a0, a1, FIN_R0, FIN_R1))
    return (base.fuse(make_eye()) if eye else base).removeSplitter()


def make_eye():
    """The extraction eye: a plate on end B's outer face (X = L), standing out EYE_L, with a hole across Y whose outer side comes to a point (45 degrees, so that it prints standing on end A)."""
    plate = Part.makeBox(EYE_L + 0.5, EYE_T, EYE_Z1 - EYE_Z0, V(L - 0.5, -EYE_T / 2.0, EYE_Z0))
    top = [e for e in plate.Edges if abs(e.BoundBox.XMin - (L + EYE_L)) < 1e-6 and abs(e.BoundBox.XMax - (L + EYE_L)) < 1e-6 and e.BoundBox.YLength > 1.0]
    plate = plate.makeFillet(EYE_FILLET, top)                                                    # the outer corners rounded (the edges across Y at the tip)
    xc, zc, r = L + EYE_L / 2.0, (EYE_Z0 + EYE_Z1) / 2.0, EYE_D / 2.0
    hole = Part.makeCylinder(r, EYE_T + 2.0, V(xc, -EYE_T / 2.0 - 1.0, zc), V(0, 1, 0))
    k = r / math.sqrt(2.0)
    pts = [V(xc + k, -EYE_T / 2.0 - 1.0, zc + k), V(xc + r * math.sqrt(2.0), -EYE_T / 2.0 - 1.0, zc), V(xc + k, -EYE_T / 2.0 - 1.0, zc - k), V(xc, -EYE_T / 2.0 - 1.0, zc), V(xc + k, -EYE_T / 2.0 - 1.0, zc + k)]
    tip = Part.Face(Part.makePolygon(pts)).extrude(V(0, EYE_T + 2.0, 0))
    return plate.cut(hole).cut(tip)


def make_lid():
    wl = WALL - GR_DEPTH + GR_CLEAR + LID_SIDE_TRIM
    xe = L - END_B - LID_END_CLEAR
    lid = prism(region(wl, H_L0, H_L1), 0.4, xe)
    for s in (1, -1):                                                                                  # the snap tongue: two slits from the trailing end (end A), hinged at X = TONGUE_L
        lid = lid.cut(radial_box(0.3, TONGUE_L, s * (TONGUE_W / 2.0 + SLIT / 2.0), SLIT, H_L0 - 0.1, H_L1 + 0.1))
    x0 = 1.8 - BUMP_L / 2.0                                                                           # centred on the notch (X 0.8 to 2.8)
    top = BUMP_H + 0.2
    bw = TONGUE_W - 2.0
    pl = [V(x, -bw / 2.0, -(H_L1 - 0.2 + h)) for x, h in ((x0, 0.0), (x0 + BUMP_RAMP, top), (x0 + BUMP_L - BUMP_RAMP, top), (x0 + BUMP_L, 0.0))]
    lid = lid.fuse(Part.Face(Part.makePolygon(pl + [pl[0]])).extrude(V(0, bw, 0)))
    for k, y in enumerate([-6.0, -3.0, 0.0, 3.0, 6.0]):                                                # vents
        for j in range(4):
            xs = 14.0 + SLOT_PITCH_X * j + (6.0 if k % 2 else 0.0)
            if xs + SLOT_L > xe - 1.0:
                continue
            if abs(y) < 5.5 and xs < TONGUE_L + 3.0:
                continue
            lid = lid.cut(radial_box(xs, xs + SLOT_L, y, SLOT_W, H_L0 - 0.1, H_L1 + 0.1))
    return lid.removeSplitter()


def place(shape, centre_deg=-90.0, x0=0.0):
    """The band's centre at angle centre_deg (degrees in the Y-Z plane from +Y towards +Z), end A at X = x0 (end B at x0 + L)."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), centre_deg - CENTRE)
    s.translate(V(x0, 0, 0))
    return s


def checks(base, lid):
    print("base: valid %s, solids %d, volume %.0f mm3;  lid: valid %s, solids %d, volume %.0f mm3" % (base.isValid(), len(base.Solids), base.Volume, lid.isValid(), len(lid.Solids), lid.Volume))
    print("base / lid overlap (lid in its grooves; 0): %.3f mm3" % base.common(lid).Volume)
    cav = prism(region(WALL, H_L1, None, R_CAV), END_A, L - END_B)
    free = cav.cut(base).cut(lid)
    print("cavity %.0f mm3 = %.1f mL (loose beads fill it); outer envelope %.0f mm3 (%.1f mL)" % (free.Volume, free.Volume / 1000.0, envelope(0, L).Volume, envelope(0, L).Volume / 1000.0))
    print("sections: flat face at %.1f from the axis, arc radius %.1f, centre thickness %.1f; width at the flat face %.1f mm, at the arc %.1f mm; cavity depth at the centre %.1f mm" % (
        HF, R_O, R_O - HF, 2 * HF * TA, 2 * R_O * math.sin(math.radians(A)), R_CAV - H_L1))
    print("fins: %.1f proud, radial band %.1f to %.1f, over the whole length; the frames' grooves are %.1f wide and %.1f deep" % (FIN_P, FIN_R0, FIN_R1, FIN_R1 - FIN_R0 + 0.5, FIN_P + 0.6))


def overhang(shape, name):
    doc = FreeCAD.ActiveDocument
    o = doc.addObject("Part::Feature", "tmp")
    o.Shape = shape
    p = os.path.join(OUT_STL, name)
    Mesh.export([o], p)
    doc.removeObject(o.Name)
    m = Mesh.Mesh(p)
    lo = min(q[2] for f in m.Facets for q in f.Points)
    oh = 0.0
    for f in m.Facets:
        if f.Normal.z < -0.707 and min(q[2] for q in f.Points) > lo + 0.05:
            oh += f.Area
    try:
        os.remove(p)
    except OSError:
        pass
    return oh


def print_base(shape):
    """Standing on end A (X = 0 on the bed, X up)."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(0, 1, 0), -90.0)
    b = s.optimalBoundingBox(True, False)
    s.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    return s


def print_lid(shape):
    """Flat face (the cage's inner face) down on the bed, the cap up."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)
    b = s.optimalBoundingBox(True, False)
    s.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    return s


def main():
    base = make_base()
    lid = make_lid()
    checks(base, lid)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("desiccant_cage")
    ob = doc.addObject("Part::Feature", "base")
    ob.Shape = base
    ol = doc.addObject("Part::Feature", "lid")
    ol.Shape = lid
    doc.recompute()
    Mesh.export([ob], os.path.join(OUT_STL, "desiccant_cage_base.stl"))
    Mesh.export([ol], os.path.join(OUT_STL, "desiccant_cage_lid.stl"))
    pb, pl = print_base(base), print_lid(lid)
    for n, sh in (("base", pb), ("lid", pl)):
        o = doc.addObject("Part::Feature", "p_" + n)
        o.Shape = sh
        Mesh.export([o], os.path.join(OUT_STL, "print", "desiccant_cage_%s_print.stl" % n))
        doc.removeObject(o.Name)
    print("overhang (facets facing the bed, in the print orientation): base %.0f mm2, lid %.0f mm2" % (overhang(pb, "_tmp_b.stl"), overhang(pl, "_tmp_l.stl")))
    doc.saveAs(os.path.join(HERE, "desiccant_cage.FCStd"))


main()
