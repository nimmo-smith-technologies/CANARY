# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Dock, third concept (2026-11-29): the cradle of tx_coil_holder.py made as two mirror halves that are held together by M3 screws and nuts, with the electronics for running from a 5 V USB power bank
inside, and the CANARY logo and name embossed on both sides as separate solids (for a second colour). Draft for iteration; tx_coil_holder.py stays as the previous draft.

Frame (as tx_coil_holder.py): X is the housing tube's axis, 0 at the camera bulkhead flange's outer face and increasing into the housing; Y is horizontal; Z is up; the axis is at the origin and the
dock is under it. The two halves meet on the plane Y = 0 (the cradle's lowest line): LEFT is Y <= 0, RIGHT is Y >= 0.

  cradle     as before: concave seat r 29.2 (tube 29.0 + 0.2), +-60 degrees about the bottom; the tabs (2.3 thick, 45 degrees either side) drop into the flange's two lower recesses at 3.5 to 5.9 mm.
  body       64 wide, base 45 below the axis, 84 long (the lock ring and the lifting clamp are at the other end of the housing, so nothing needs a bay); the cradle's rim is flat at 14.6 below the axis.
  coil       the bent transmitter coil (42 x 2.5) lies 1.0 mm behind the seat in a pocket (X 28.8 to 72.6, centred on the receiver coil at X 50.7, 43.8 long for a coil whose leads overlap it to 43.4; radii 30.2 to 33.2: 3.0 wide for the 2.5 coil), closed at both ends, half in each half; a slot through the floor
             under the pocket takes the coil's leads to the electronics.
  cavity     under the pocket, X 29.5 (where the pocket starts) to 71: a curved band of constant height (7.8 mm, radial) between the underside of the coil slot (r 35.2) and an arc concentric with it (r 43.0),
             out to the side walls. The boost board (16 x 16 x 6) and the Tx driver board (25 x 15, height assumed 5, turned across the dock) lie in the middle of the band, where it is nearly flat,
             in line along X: the boost board 2.5 mm past the cable's end, the Tx board behind it; their tops are 0.8 mm under the roof (Z = -36), their undersides at Z = -42 (boost) and -41 (Tx): they stand on posts or pads, the floor being up to 1.2 mm below.
  cable      a 4.6 mm hole along X at Z = -41 from the rear end face (X = 0, the bulkhead end) into the cavity, 5 mm past its front wall (a groove in the floor): the cable (USB-A tail to a power bank)
             is pinched between the halves. The lead slot from the pocket's edge (X = 28.8) takes the coil's leads.
  screws     three M3 x 12 (3.6 holes) across the joint, along Y, at X = 6 and 24 (Z = -35, in the solid front block, clear of the cable) and X = 77.5 (Z = -35, in the rear end block): the head in a 6.4
             counterbore in the LEFT half, 23.8 deep (the head's seat is 8.2 from the joint), and the nut (AF 5.9, 2.8 thick, flats up and down) in a hex channel open to the outside in the RIGHT half
             (pushed in from the side, as in lifting_clamp.py), its inner face 0.5 mm past the joint.
  chamfers   0.5 mm on the outer edges of the two end faces and of the two side faces.
  branding   the logo (0.34 scale of the spine's mark) and CANARY (8 mm capitals, centred on the logo) on both outer sides, each as a separate solid that is flush with the outer face (it stood 0.7 mm proud until 2026-12-01) and reaches 1.0 mm into a pocket of the half
             (the INLAY body): print the plain half for no branding, or the inlay and the mark together, the mark in a second colour. On the right side the lettering reads towards -X (seen from outside).

Print each half with its outer (logo) face on the bed, so that supports are needed only for the screw wells and channels, not for the coil slot (the print copies are rotated that way, all the parts of one half
with the same placement; the marks are flush, so they lie on the bed with the body).

Run:  flatpak run --filesystem=<repo> --env=DOCK_DIR=<this folder> --env=SPACER_DIR=<../housing-spacer> --command=freecadcmd org.freecad.FreeCAD dock_halves.py
Writes dock_halves.FCStd and the STL files (dock_half_L|R, _inlay, _mark) into ../../exports/stl/dock/ (print copies in print/), and prints the fit checks.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("DOCK_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "dock"))
SPD = os.environ.get("SPACER_DIR") or os.path.normpath(os.path.join(HERE, "..", "housing-spacer"))
FONT = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"          # inside the FreeCAD flatpak

# the previous draft's cradle, tabs and coil numbers, and the spine's logo
_g = {"__name__": "txh"}
exec(compile(open(os.path.join(HERE, "tx_coil_holder.py")).read().rsplit("\nmain()", 1)[0] + "\n", "tx_coil_holder.py", "exec"), _g)
os.environ["SPACER_DIR"] = SPD
_h = {"__name__": "hs"}
exec(compile(open(os.path.join(SPD, "housing_spacer.py")).read().rsplit("\nmain()", 1)[0] + "\n", "housing_spacer.py", "exec"), _h)

TUBE_R, FACE_R = _g["TUBE_R"], _g["FACE_R"]
POCKET_R_IN, POCKET_HALF_DEG = _g["POCKET_R_IN"], _g["POCKET_HALF_DEG"]
COIL_R_OUT = _g["POCKET_R_OUT"]                   # the coil's back face: 2.5 mm behind the pocket's front wall
POCKET_EXTRA = 0.5                                # the coil slot is this much wider (radially) than the coil, from 2.5 to 3.0 mm: the front wall stays 1.0 mm
POCKET_R_OUT = COIL_R_OUT + POCKET_EXTRA
COIL_CENTRE_X, COIL_ID = _g["COIL_CENTRE_X"], _g["COIL_ID"]
CRADLE_HALF_DEG = 60.0

# ---- the dock -----------------------------------------------------------------------------------------------------------------
LEN = 84.0
HALF_W = 32.0
BASE_Z = -45.0
POCKET_GROW = 1.4                                 # the pocket is this much longer along X than the 42.4 of tx_coil_holder.py: 43.8, for a 43.4 coil (with its leads' overlap) and the same 0.4 allowance; both ends move by half of it,
                                                  # so the pocket stays centred on the receiver coil (COIL_CENTRE_X)
SLOT_X0 = COIL_CENTRE_X - (_g["POCKET_LEN"] + POCKET_GROW) / 2.0
POCKET_X1 = COIL_CENTRE_X + (_g["POCKET_LEN"] + POCKET_GROW) / 2.0
Z_RIM = -FACE_R * math.cos(math.radians(CRADLE_HALF_DEG))
Y_EDGE = FACE_R * math.sin(math.radians(CRADLE_HALF_DEG))
FLOOR_R = POCKET_R_OUT + 2.0                     # the pocket's floor: 2.0 mm under the coil
SLAB = 3.0                                       # the tray floor at the middle is at least this thick (the cavity's floor is an arc: see CAV_H)
WALL = 2.5                                       # the side walls round the cavity
CAV_X0, CAV_X1 = _g["SLOT_X0"], 71.0            # the cavity starts where the coil pocket did before it was lengthened (29.5)
CAV_H = 7.8                                      # the cavity's radial height: its floor is an arc concentric with the underside of the curved coil slot (radius FLOOR_R), CAV_H below it
CAV_FLOOR_R = FLOOR_R + CAV_H
LEAD_SLOT = (SLOT_X0, 36.5, 6.0)                 # X0, X1, half width in Y: leads from the pocket's edge into the cavity
CABLE_D, CABLE_Z = 4.6, -41.0
CABLE_INTO_CAVITY = 5.0                          # the cable hole carries on this far into the cavity (a groove in the floor)
CHAMFER = 0.5                                    # on the end faces' and the side faces' outer edges
# boards (reference; 2026-11-29: boost 16 x 16 x 6; the Tx board 25 x 15 from the 2026-10-28 plan, its height assumed 5)
TX_BOARD = (54.5, 69.5, -12.5, 12.5, 5.0, -41.0)  # X0, X1, Y0, Y1, height, Z of the underside: turned so that its 25 mm lie across the dock
BOOST_BOARD = (37.0, 53.0, -8.0, 8.0, 6.0, -42.0)  # on the centre line, 2.5 mm past the cable's end, where the arched roof is lowest; both boards' tops are 0.8 mm under it (Z = -36)

# screws
M3_CLEAR, HEAD_R, NUT_AF, NUT_T = 3.6, 3.2, 5.9, 2.8
SCREW_L = 12.0                                   # M3 x 12
NUT_Y0 = 0.5                                     # the nut's inner face, from the joint plane, in the right half
SEAT_Y = NUT_Y0 + NUT_T + 0.5 - SCREW_L          # the head's seat in the left half: the screw's tip stands 0.5 mm out of the nut
HEAD_WELL_DEPTH = HALF_W + SEAT_Y                # the counterbore, from the outer face of the left half
SCREWS = [(6.0, -35.0), (24.0, -35.0), (77.5, -35.0)]       # X, Z (the cable runs along Z = -41 below the front two)

# branding
INLAY_DEPTH, EMBOSS = 1.0, 0.0                   # the marks reach INLAY_DEPTH into the half and stand EMBOSS proud (flush from 2026-12-01: 0.7 before; a proud mark cannot be printed on the bed)
LOGO_SCALE = 0.34
LOGO_POS = (15.0, -24.0)                         # centre X, Z of the logo on each side: between the two front screws' wells
TEXT = "CANARY"
CAP_H, LETTER_GAP = 8.0, 1.6
TEXT_POS = (54.5, -24.0)                         # centred on the logo's height


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(r, x0, x1, y=0.0, z=0.0):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def wedge_x(x0, x1, phi0, phi1, side, r_big=60.0):
    """Wedge about the axis from phi0 to phi1 degrees measured from the bottom (-Z) towards side * Y, extruded along X."""
    pts = [V(x0, 0, 0)]
    n = max(4, int(abs(phi1 - phi0) / 3))
    for i in range(n + 1):
        phi = math.radians(phi0 + (phi1 - phi0) * i / n)
        pts.append(V(x0, side * r_big * math.sin(phi), -r_big * math.cos(phi)))
    pts.append(V(x0, 0, 0))
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def annulus_wedge(r0, r1, x0, x1, phi0, phi1, side):
    return cyl_x(r1, x0, x1).cut(cyl_x(r0, x0 - 1.0, x1 + 1.0)).common(wedge_x(x0 - 0.5, x1 + 0.5, phi0, phi1, side))


def body_profile():
    a, b = V(0, -HALF_W, BASE_Z), V(0, HALF_W, BASE_Z)
    c, d = V(0, HALF_W, Z_RIM), V(0, Y_EDGE, Z_RIM)
    e, f = V(0, -Y_EDGE, Z_RIM), V(0, -HALF_W, Z_RIM)
    edges = [Part.LineSegment(a, b).toShape(), Part.LineSegment(b, c).toShape(), Part.LineSegment(c, d).toShape(),
             Part.Arc(d, V(0, 0, -FACE_R), e).toShape(), Part.LineSegment(e, f).toShape(), Part.LineSegment(f, a).toShape()]
    return Part.Face(Part.Wire(edges))


def make_cavity():
    """The cavity: a curved band of constant height CAV_H under the curved coil slot (between the arcs of radius FLOOR_R and CAV_FLOOR_R), between the two side walls."""
    w = HALF_W - WALL
    band = cyl_x(CAV_FLOOR_R, CAV_X0, CAV_X1).cut(cyl_x(FLOOR_R, CAV_X0 - 1.0, CAV_X1 + 1.0))
    return band.common(box(CAV_X0 - 1.0, CAV_X1 + 1.0, -w, w, BASE_Z, Z_RIM))


def chamfered_prism():
    """The body's block with the outer edges of the two end faces and of the two side faces chamfered."""
    prism = body_profile().extrude(V(LEN, 0, 0))
    edges = []
    for e in prism.Edges:
        xs = [v.Point.x for v in e.Vertexes]
        ys = [v.Point.y for v in e.Vertexes]
        on_end = all(abs(x) < 1e-6 for x in xs) or all(abs(x - LEN) < 1e-6 for x in xs)
        on_side = all(abs(abs(y) - HALF_W) < 1e-6 for y in ys)
        if on_end or on_side:
            edges.append(e)
    return prism.makeChamfer(CHAMFER, edges)


def make_body():
    """The whole dock (both halves), without the screw holes and branding."""
    s = chamfered_prism()
    for sign in (-1, 1):
        s = s.fuse(_g["make_tab"](sign))
    s = s.removeSplitter()
    # the coil pocket (closed at both ends) and the lead slot
    pocket = cyl_x(POCKET_R_OUT, SLOT_X0, POCKET_X1).cut(cyl_x(POCKET_R_IN, SLOT_X0 - 1.0, POCKET_X1 + 1.0)).common(wedge_x(SLOT_X0 - 0.5, POCKET_X1 + 0.5, -POCKET_HALF_DEG, POCKET_HALF_DEG, 1))
    pocket = pocket.fuse(cyl_x(POCKET_R_OUT, SLOT_X0, POCKET_X1).cut(cyl_x(POCKET_R_IN, SLOT_X0 - 1.0, POCKET_X1 + 1.0)).common(wedge_x(SLOT_X0 - 0.5, POCKET_X1 + 0.5, -POCKET_HALF_DEG, POCKET_HALF_DEG, -1)))
    s = s.cut(pocket)
    # the cavity under the pocket's floor
    s = s.cut(make_cavity())
    s = s.cut(box(LEAD_SLOT[0], LEAD_SLOT[1], -LEAD_SLOT[2], LEAD_SLOT[2], -FLOOR_R - 1.0, -POCKET_R_IN))
    # the cable's hole through the rear end block
    s = s.cut(cyl_x(CABLE_D / 2.0, -1.0, CAV_X0 + CABLE_INTO_CAVITY, 0.0, CABLE_Z))
    return s.removeSplitter()


def hex_prism(xs, zs, y0, y1):
    """Hexagon of the nut in the X-Z plane (flats up and down, corners along X), from y0 to y1."""
    rr = NUT_AF / math.sqrt(3.0)
    pts = [V(xs + rr * math.cos(math.radians(60 * i)), y0, zs + rr * math.sin(math.radians(60 * i))) for i in range(6)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, y1 - y0, 0))


def make_halves():
    body = make_body()
    left = body.common(box(-1.0, LEN + 1.0, -HALF_W - 5.0, 0.0, BASE_Z - 1.0, 40.0))
    right = body.common(box(-1.0, LEN + 1.0, 0.0, HALF_W + 5.0, BASE_Z - 1.0, 40.0))
    for xs, zs in SCREWS:
        left = left.cut(Part.makeCylinder(M3_CLEAR / 2.0, HALF_W + 2.0, V(xs, -HALF_W - 1.0, zs), V(0, 1, 0)))
        left = left.cut(Part.makeCylinder(HEAD_R, HEAD_WELL_DEPTH + 1.0, V(xs, -HALF_W - 1.0, zs), V(0, 1, 0)))
        right = right.cut(Part.makeCylinder(M3_CLEAR / 2.0, HALF_W + 2.0, V(xs, -1.0, zs), V(0, 1, 0)))
        right = right.cut(hex_prism(xs, zs, NUT_Y0, HALF_W + 1.0))
    return left.removeSplitter(), right.removeSplitter(), body


# ---- the branding -------------------------------------------------------------------------------------------------------------
def letter_face(ch, size):
    wires = [Part.Face(w) for w in Part.makeWireString(ch, FONT, size, 0)[0]]
    wires.sort(key=lambda f: -f.Area)
    face = wires[0]
    for hole in wires[1:]:
        face = face.cut(hole)
    return face


def mark_local():
    """The logo and the word as solids in a local frame: u along the reading direction, v up, w outwards from the wall (INLAY_DEPTH below it to EMBOSS above), centred on (0, 0)
    for the logo and on the word's centre for the lettering: (logo list, letter list)."""
    thick = INLAY_DEPTH + EMBOSS
    umax = (_h["LOGO_CLIP_X"] - _h["LOGO_CENTRE"][0]) * LOGO_SCALE
    logo = []
    for f in _h["logo_faces"](LOGO_SCALE):
        solid = f.extrude(V(0, 0, thick)).common(box(-100.0, umax, -100.0, 100.0, -1.0, thick + 1.0))
        solid.translate(V(0, 0, -INLAY_DEPTH))
        logo.append(solid)
    size = 10.0 * CAP_H / letter_face("A", 10.0).BoundBox.YLength
    faces = [letter_face(ch, size) for ch in TEXT]
    widths = [f.BoundBox.XLength for f in faces]
    total = sum(widths) + LETTER_GAP * (len(TEXT) - 1)
    letters, u = [], -total / 2.0
    for f, w in zip(faces, widths):
        bb = f.BoundBox
        f = f.translated(V(u - bb.XMin, -CAP_H / 2.0 - 0.0, 0))
        solid = f.extrude(V(0, 0, thick))
        solid.translate(V(0, 0, -INLAY_DEPTH))
        letters.append(solid)
        u += w + LETTER_GAP
    return logo, letters, total


def place(shapes, x0, z0, side):
    """Move local solids onto the outer wall: side -1 is the left wall (reads towards +X seen from outside), +1 the right (towards -X)."""
    if side < 0:
        m = FreeCAD.Matrix(1, 0, 0, x0, 0, 0, -1, -HALF_W, 0, 1, 0, z0, 0, 0, 0, 1)
    else:
        m = FreeCAD.Matrix(-1, 0, 0, x0, 0, 0, 1, HALF_W, 0, 1, 0, z0, 0, 0, 0, 1)
    out = []
    for s in shapes:
        c = s.copy()
        c.transformShape(m)
        out.append(c)
    return out


def make_marks():
    logo, letters, total = mark_local()
    marks = {}
    for side, name in ((-1, "L"), (1, "R")):
        parts = place(logo, LOGO_POS[0], LOGO_POS[1], side) + place(letters, TEXT_POS[0], TEXT_POS[1], side)
        marks[name] = Part.makeCompound(parts)
    return marks, total


# ---- reference parts ----------------------------------------------------------------------------------------------------------
def make_boards():
    tx = box(TX_BOARD[0], TX_BOARD[1], TX_BOARD[2], TX_BOARD[3], TX_BOARD[5], TX_BOARD[5] + TX_BOARD[4])
    bo = box(BOOST_BOARD[0], BOOST_BOARD[1], BOOST_BOARD[2], BOOST_BOARD[3], BOOST_BOARD[5], BOOST_BOARD[5] + BOOST_BOARD[4])
    return tx, bo


def make_coil_envelope():
    ring = cyl_x(COIL_R_OUT, SLOT_X0, POCKET_X1).cut(cyl_x(POCKET_R_IN, SLOT_X0 - 1.0, POCKET_X1 + 1.0))
    ring = ring.common(wedge_x(SLOT_X0 - 0.5, POCKET_X1 + 0.5, -POCKET_HALF_DEG, POCKET_HALF_DEG, 1)).fuse(
        ring.common(wedge_x(SLOT_X0 - 0.5, POCKET_X1 + 0.5, -POCKET_HALF_DEG, POCKET_HALF_DEG, -1)))
    return ring.cut(Part.makeCylinder(COIL_ID / 2.0, 10.0, V(COIL_CENTRE_X, 0, -40.0), V(0, 0, 1)))


def make_tube():
    return cyl_x(TUBE_R, _g["INNER_FACE_X"], LEN + 5.0)                 # the tube starts at the flange's inner face (the tabs stand in the flange's recesses before it)


def print_frame(shape, side, ref=None):
    """The outer (logo) face on the bed. Returns (shape, offset): pass ref (the offset) to give the other parts of the half the same placement."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), 90.0 if side == "L" else -90.0)
    if ref is None:
        bb = s.BoundBox
        ref = V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin)
    s.translate(ref)
    return s, ref


def vol(a, b):
    return a.common(b).Volume


def main():
    left, right, body = make_halves()
    marks, total = make_marks()
    inlay = {"L": left.cut(marks["L"]), "R": right.cut(marks["R"])}
    plain = {"L": left, "R": right}
    for k in "LR":
        assert plain[k].isValid() and len(plain[k].Solids) == 1, k
        assert inlay[k].isValid() and len(inlay[k].Solids) == 1, k
    tx, bo = make_boards()
    tube = make_tube()
    print("dock: %.0f long, %.0f wide, base %.0f below the axis; halves L %.0f mm3 (%.1f g), R %.0f mm3 (%.1f g) at 1.27 g/cm3; halves overlap %.3f mm3 (0 = good); halves together minus the whole body = %.3f mm3 (the screw holes and wells)" % (
        LEN, 2 * HALF_W, -BASE_Z, plain["L"].Volume, plain["L"].Volume * 1.27e-3, plain["R"].Volume, plain["R"].Volume * 1.27e-3, vol(plain["L"], plain["R"]),
        plain["L"].Volume + plain["R"].Volume - body.Volume + sum(0.0 for _ in range(0))))
    probe = cyl_x(POCKET_R_OUT - 0.2, 15.0, 80.0).cut(cyl_x(POCKET_R_IN + 0.2, 14.0, 81.0)).common(wedge_x(14.5, 80.5, -POCKET_HALF_DEG + 2.0, POCKET_HALF_DEG - 2.0, 1)).fuse(
        cyl_x(POCKET_R_OUT - 0.2, 15.0, 80.0).cut(cyl_x(POCKET_R_IN + 0.2, 14.0, 81.0)).common(wedge_x(14.5, 80.5, -POCKET_HALF_DEG + 2.0, POCKET_HALF_DEG - 2.0, -1)))
    hole = probe.cut(body).BoundBox                                         # the pocket as cut in the body: its X extent
    print("coil pocket as cut: X %.2f to %.2f (%.2f long), centre %.2f; receiver coil centre %.2f (%.2f from the inner face %.1f): offset %.3f mm" % (
        hole.XMin, hole.XMax, hole.XLength, (hole.XMin + hole.XMax) / 2.0, COIL_CENTRE_X, _g["RX_COIL_CENTRE_FROM_INNER_FACE"], _g["INNER_FACE_X"], (hole.XMin + hole.XMax) / 2.0 - COIL_CENTRE_X))
    print("tube: overlap with the dock %.3f mm3 (0 = clear); the seat stands %.2f mm off the tube" % (vol(body, tube), FACE_R - TUBE_R))
    def under(bd):                                      # the floor below the board's underside at its side edge (it needs posts or pads)
        return bd[5] + math.sqrt(CAV_FLOOR_R ** 2 - bd[3] ** 2)
    print("boards: overlap with the dock %.3f / %.3f mm3 (Tx / boost); roof clearance over the board tops (at the middle, where the roof is lowest) %.2f / %.2f mm; the floor is %.2f / %.2f mm below their undersides at the side edges (they need posts or pads), %.2f / %.2f at the middle; %.1f mm between the boards" % (
        vol(body, tx), vol(body, bo), -FLOOR_R - (TX_BOARD[5] + TX_BOARD[4]), -FLOOR_R - (BOOST_BOARD[5] + BOOST_BOARD[4]), under(TX_BOARD), under(BOOST_BOARD),
        TX_BOARD[5] + CAV_FLOOR_R, BOOST_BOARD[5] + CAV_FLOOR_R, TX_BOARD[0] - BOOST_BOARD[1]))
    cable = Part.makeCylinder(CABLE_D / 2.0, CAV_X0 + CABLE_INTO_CAVITY + 1.0, V(-1.0, 0, CABLE_Z), V(1, 0, 0))
    print("cable (%.1f) from the rear end (X = 0) to %.1f mm into the cavity: overlap with the boards %.3f mm3; boards to the cable %.2f / %.2f mm; cable vs the screws' holes: the nut channels come to %.2f mm from it" % (
        CABLE_D, CABLE_INTO_CAVITY, vol(tx, cable) + vol(bo, cable), tx.distToShape(cable)[0], bo.distToShape(cable)[0],
        min(hex_prism(xs, zs, NUT_Y0, HALF_W + 1.0).distToShape(cable)[0] for xs, zs in SCREWS)))
    void = [make_cavity(), make_coil_envelope()]
    for xs, zs in SCREWS:
        nut = hex_prism(xs, zs, NUT_Y0, HALF_W + 1.0)
        well = Part.makeCylinder(HEAD_R, HEAD_WELL_DEPTH, V(xs, -HALF_W, zs), V(0, 1, 0))
        print("screw X %.0f Z %.0f: nut channel %.2f mm from the cavity and %.2f from the coil pocket; head well %.2f mm from the logo/lettering inlay on the left, nut channel %.2f mm from it on the right; base %.1f mm below the screw axis" % (
            xs, zs, nut.distToShape(void[0])[0], nut.distToShape(void[1])[0], min(well.distToShape(m)[0] for m in marks["L"].Solids),
            min(hex_prism(xs, zs, NUT_Y0, HALF_W + 1.0).distToShape(m)[0] for m in marks["R"].Solids), zs - BASE_Z))
    # marks
    print("marks: L %d solids %.0f mm3, R %d solids %.0f mm3; word %.1f mm long; inlay + mark - plain half: L %.3f, R %.3f mm3 (must equal the proud part, %.0f mm3); mark overlap with the inlay body %.3f / %.3f mm3" % (
        len(marks["L"].Solids), sum(s.Volume for s in marks["L"].Solids), len(marks["R"].Solids), sum(s.Volume for s in marks["R"].Solids), total,
        abs(inlay["L"].Volume + sum(s.Volume for s in marks["L"].Solids) - plain["L"].Volume), abs(inlay["R"].Volume + sum(s.Volume for s in marks["R"].Solids) - plain["R"].Volume),
        sum(s.Volume for s in marks["L"].Solids) * EMBOSS / (INLAY_DEPTH + EMBOSS), vol(inlay["L"], marks["L"]), vol(inlay["R"], marks["R"])))
    for k in "LR":
        bb = marks[k].BoundBox
        print("mark %s: X %.1f to %.1f, Y %.1f to %.1f, Z %.1f to %.1f" % (k, bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))
    try:
        fl = _g["flange_in_dock_frame"]([o for o in FreeCAD.openDocument(_g["FLANGE_FILE"]).Objects if getattr(o, "Shape", None) is not None and not o.Shape.isNull() and o.Shape.Solids][0].Shape)
        print("flange model: overlap with the dock %.3f mm3 (0 = clear), closest %.2f mm" % (vol(body, fl), body.distToShape(fl)[0]))
    except Exception as e:
        print("flange check skipped: %s" % e)

    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("dock_halves")
    for name, sh in (("half_L", plain["L"]), ("half_R", plain["R"]), ("half_L_inlay", inlay["L"]), ("half_R_inlay", inlay["R"]), ("mark_L", marks["L"]), ("mark_R", marks["R"]),
                     ("tx_board", tx), ("boost_board", bo), ("coil_envelope", make_coil_envelope())):
        doc.addObject("Part::Feature", name).Shape = sh
    doc.recompute()
    for k in "LR":
        _, ref = print_frame(plain[k], k)
        for stem, sh in (("dock_half_%s" % k, plain[k]), ("dock_half_%s_inlay" % k, inlay[k]), ("dock_half_%s_mark" % k, marks[k])):
            for fn, shape in ((os.path.join(OUT_STL, stem + ".stl"), sh), (os.path.join(OUT_STL, "print", stem + "_print.stl"), print_frame(sh, k, ref)[0])):
                o = doc.addObject("Part::Feature", "tmp")
                o.Shape = shape
                Mesh.export([o], fn)
                doc.removeObject(o.Name)
        m = Mesh.Mesh(os.path.join(OUT_STL, "print", "dock_half_%s_print.stl" % k))
        pr = print_frame(plain[k], k)[0]
        bed = sum(f.Area for f in pr.Faces if f.BoundBox.ZMax < 0.01)
        print("print copy %s: %.1f x %.1f x %.1f mm, outer face down (%.0f mm2 of it flat on the bed); mesh solid=%s facets=%d" % (k, pr.BoundBox.XLength, pr.BoundBox.YLength, pr.BoundBox.ZLength, bed, m.isSolid(), m.CountFacets))
    doc.saveAs(os.path.join(HERE, "dock_halves.FCStd"))


main()
