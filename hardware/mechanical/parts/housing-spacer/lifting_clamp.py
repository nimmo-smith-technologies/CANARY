# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Lifting clamp (issue #21): a one-piece ring that clamps round a housing's acrylic tube (outer diameter 58) and carries the line the instrument is lowered on. Two are used, one on each housing, set apart along the
instrument (the further apart, the steadier it hangs), and the lines (or a bridle) go up from them.

  ring    bore 58.4 (the tube's 58 and 0.4 clear), wall 4, 14 wide. It is split at the bottom (2 mm) and the split is drawn shut by one M3 screw and nut across two ears: closing the 2 mm shrinks the bore by about 0.6, so
          it grips the tube (about 0.2 mm of squeeze). Being one piece, a screw that comes loose leaves the ring on the tube, it does not fall apart.
  line    a hole of 6 mm (for a line up to 5 mm) runs along the tube's axis through a boss at the top, close to the tube (1 mm of wall between the hole and the bore): the line lies along the housing's side.
  cable   one more boss and hole, 45 degrees from the vertical towards +X (the line boss is at the top, on the vertical): the angle at which the external cable runs against the tube, inside the lock ring, past the
          top inner corner of the spine's strap (housing_spacer.py prints the cable's position). One pass is enough: the cable runs along the tubes and across the gap on one side only. Both clamps are put on with the same
          orientation about the tube, so that the pass is on the same side on both housings.
  screw   M3, along X through the ears, the head in a counterbore in one ear and the nut in a hex pocket in the other (the pocket is open outwards: the nut is pushed in from the side).

Frame: Z is the tube's axis (0 at the ring's lower face; the ring is printed on that face, axis up, so the filament runs round the ring and the line hole and the screw's axis are all in the layers' plane or along the build
direction: nothing overhangs but the nut pocket's roof), Y is up (the line boss at +Y, the split at -Y), X is across.

Run:  flatpak run --filesystem=<repo> --env=SPACER_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD lifting_clamp.py
Writes lifting_clamp.FCStd and ../../exports/stl/housing-spacer/lifting_clamp.stl (plain, no lettering), lifting_clamp_inlay.stl and lifting_clamp_mark.stl (the lettered clamp as two parts
that fit together: the lettering can be printed in another colour), and prints the checks.
"""
import math
import os

import FreeCAD
import Mesh
import MeshPart
import Part

V = FreeCAD.Vector
HERE = os.environ.get("SPACER_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-spacer"))

TUBE_R = 29.0                       # the acrylic tube's outer radius (Alex, 2026-11-23)
BORE_R = TUBE_R + 0.2
WALL = 4.0
OUT_R = BORE_R + WALL
W = 14.0                            # width along the tube
SPLIT = 2.0
EAR_X0, EAR_X1 = 1.0, 8.0          # the ears: from the split out to X +-8 (sized for an M3 x 12 screw)
EAR_DOWN = 5.5                      # how far below the ring's outer radius they reach
SCREW_Y = TUBE_R + 0.2 + 4.5        # the screw's axis, below the tube's axis (close to the tube's circumference)
FILLET = 2.0
CHAMFER = 1.0                        # 45 degrees, on the outside edges and at both ends of the line hole
LINE_ANGLE = 90.0                                        # the line boss at the top (+Y)
CABLE_FROM_VERTICAL = 45.0                               # the cable's pass: this far from the vertical towards +X (the angle of the cable's line in housing_spacer.py: against the tube inside the lock ring and resting on the spine's top face plane)
BOSS_ANGLES = (LINE_ANGLE, 90.0 - CABLE_FROM_VERTICAL)  # the line boss and the cable boss, alike: a 6 mm hole along the tube close to it
M3_CLEAR, HEAD_R, HEAD_DEPTH = 3.6, 3.2, 3.2
NUT_AF, NUT_T = 5.9, 2.8
LINE_D = 6.0
LINE_R_CENTRE = BORE_R + 0.5                           # the hole breaks into the bore: the line lies against the tube
TEXT = "CANARY"
FONT = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"     # inside the FreeCAD flatpak
CAP_H, EMBOSS, LETTER_GAP = 7.0, 0.6, 1.4                # capital height, how far the letters stand proud, gap between letters (mm): 7 mm tall (8 before the cable boss) so that the word clears it
TEXT_CENTRES = (-16.0, 196.0)                            # the word on each side, centred on these angles (from +X towards +Y): turned 16 degrees down from each side's axis (mirror images), away from the cable boss at 45 degrees (+X side) and the line boss
BOSS_R = LINE_D + 1.0                         # the boss wall round the hole is as thick as the ring (4 mm): 3 + 4 = 7


def cyl_z(r, x, y, z0=-1.0, z1=W + 1.0):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def fillet_corners(c):
    """Round the inside corners where the boss and the ears meet the ring and the ears' outside corners (edges along Z)."""
    sel = []
    for e in c.Edges:
        if len(e.Vertexes) != 2:
            continue
        a, b = e.Vertexes[0].Point, e.Vertexes[1].Point
        if abs(a.x - b.x) > 1e-6 or abs(a.y - b.y) > 1e-6 or abs(a.z - b.z) < W - 0.1:
            continue
        r = math.hypot(a.x, a.y)
        ang = math.degrees(math.atan2(a.y, a.x))
        phi = math.degrees(math.acos((LINE_R_CENTRE ** 2 + OUT_R ** 2 - BOSS_R ** 2) / (2.0 * LINE_R_CENTRE * OUT_R)))      # where a boss's circle meets the ring's outside, either side of its axis
        at_boss = any(abs((ang - (ba + sg * phi) + 180.0) % 360.0 - 180.0) < 0.5 for ba in BOSS_ANGLES for sg in (-1.0, 1.0))
        inside = abs(r - OUT_R) < 0.05 and (at_boss or (a.y < -25.0 and abs(a.x) > 5.0))
        outside = abs(abs(a.x) - EAR_X1) < 1e-6 and abs(a.y + OUT_R + EAR_DOWN) < 1e-6
        if inside or outside:
            sel.append(e)
    print("fillets on %d edges" % len(sel))
    return c.makeFillet(FILLET, sel)


def letter_face(ch, size):
    """A glyph as a face in the XY plane (baseline y = 0), holes cut out."""
    wires = [Part.Face(w) for w in Part.makeWireString(ch, FONT, size, 0)[0]]
    wires.sort(key=lambda f: -f.Area)
    face = wires[0]
    for hole in wires[1:]:
        face = face.cut(hole)
    return face


def emboss_text(phi_centre):
    """TEXT around the ring's outside, centred at the angle phi_centre (from +X towards +Y), reading in the direction of increasing angle, letters upright along Z."""
    size = 10.0 * CAP_H / letter_face("A", 10.0).BoundBox.YLength
    faces = [letter_face(ch, size) for ch in TEXT]
    widths = [f.BoundBox.XLength for f in faces]
    total = sum(widths) + LETTER_GAP * (len(TEXT) - 1)
    out, s0 = [], -total / 2.0
    z0 = (W - CAP_H) / 2.0
    for f, w in zip(faces, widths):
        bb = f.BoundBox
        phi = phi_centre + (s0 + w / 2.0) / OUT_R
        t, n = V(-math.sin(phi), math.cos(phi), 0), V(math.cos(phi), math.sin(phi), 0)
        f = f.translated(V(-(bb.XMin + w / 2.0), 0, 0))             # the letter's centre on x = 0
        prism = f.extrude(V(0, 0, 1.0 + EMBOSS))                    # local z is the radial direction
        m = FreeCAD.Matrix(t.x, 0, n.x, 0, t.y, 0, n.y, 0, 0, 1, 0, 0, 0, 0, 0, 1)
        m.A14, m.A24, m.A34 = (OUT_R - 1.0) * n.x, (OUT_R - 1.0) * n.y, z0
        out.append(prism.transformGeometry(m))
        s0 += w + LETTER_GAP
    return out, total


def chamfer_ends(c):
    """45 degree chamfer, CHAMFER mm, on the outside edges at the clamp's lower and upper faces."""
    sel = [e for e in c.Edges if all(abs(v.Point.z) < 1e-6 or abs(v.Point.z - W) < 1e-6 for v in e.Vertexes) and abs(e.BoundBox.ZLength) < 1e-6]
    print("chamfers on %d edges" % len(sel))
    return c.makeChamfer(CHAMFER, sel)


def make_clamp(text=True):
    # the outside first: the ring, the boss at the top for the line and the ears at the bottom, then the fillets and the chamfers
    ring = cyl_z(OUT_R, 0, 0, 0.0, W)
    bosses = [cyl_z(BOSS_R, LINE_R_CENTRE * math.cos(math.radians(a)), LINE_R_CENTRE * math.sin(math.radians(a)), 0.0, W) for a in BOSS_ANGLES]
    ears = [box(x0, x1, -(OUT_R + EAR_DOWN), -(BORE_R + 1.0), 0.0, W) for x0, x1 in ((EAR_X0, EAR_X1), (-EAR_X1, -EAR_X0))]
    c = ring.fuse(bosses + ears).removeSplitter()
    c = fillet_corners(c)
    c = chamfer_ends(c)
    # then the cuts (the screw's counterbore and nut pocket also cut the ring's side and the fillets)
    c = c.cut(cyl_z(BORE_R, 0, 0))
    for a in BOSS_ANGLES:                                                                 # the line hole and the two cable holes
        hx, hy = LINE_R_CENTRE * math.cos(math.radians(a)), LINE_R_CENTRE * math.sin(math.radians(a))
        c = c.cut(cyl_z(LINE_D / 2.0, hx, hy))
        for z0, dz in ((-0.1, 1.0), (W + 0.1, -1.0)):                                     # 45 degree chamfers at both ends of each hole
            c = c.cut(Part.makeCone(LINE_D / 2.0 + CHAMFER + 0.1, LINE_D / 2.0, CHAMFER + 0.1, V(hx, hy, z0), V(0, 0, dz)))
    c = c.cut(box(-SPLIT / 2.0, SPLIT / 2.0, -(OUT_R + EAR_DOWN + 1.0), -BORE_R + 0.5, -1.0, W + 1.0))   # the split
    ys, zs = -SCREW_Y, W / 2.0
    out = 6.0                                                                             # the cuts start beyond the ring's side too (it reaches X 13.1 at the head's level), so the head and the nut clear it and the fillets
    c = c.cut(Part.makeCylinder(M3_CLEAR / 2.0, 2 * (EAR_X1 + out), V(-EAR_X1 - out, ys, zs), V(1, 0, 0)))   # the screw's hole through both ears
    c = c.cut(Part.makeCylinder(HEAD_R, HEAD_DEPTH + out, V(-EAR_X1 - out, ys, zs), V(1, 0, 0)))             # the head's counterbore (left ear)
    # the nut's pocket (right ear): a hexagon, open outwards
    ang = [math.radians(30.0 + 60.0 * i) for i in range(6)]      # a flat faces the tube
    rr = NUT_AF / math.sqrt(3.0)
    pts = [V(EAR_X1 - NUT_T, ys + rr * math.cos(a), zs + rr * math.sin(a)) for a in ang]
    hexf = Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(NUT_T + out, 0, 0))
    c = c.cut(hexf)
    if text:
        c = c.fuse(mark_solid()).removeSplitter()
    return c.removeSplitter()


def mark_solid():
    """CANARY on each side as one compound of letter prisms, each reaching 1 mm below the ring's outside (so the plain clamp with this cut out of it is the inlay body)."""
    letters = []
    for deg in TEXT_CENTRES:
        letters += emboss_text(math.radians(deg))[0]
    return Part.makeCompound(letters)


def main():
    c = make_clamp()                                                 # with the lettering, for the checks
    plain = make_clamp(text=False)                                   # no lettering, no pocket: print this for an unbranded clamp
    mark = mark_solid()                                              # the lettering as its own solid ...
    inlay = plain.cut(mark)                                          # ... and the clamp with its pocket: print both for a branded clamp (the lettering in the same or another colour)
    print("branding parts: plain %.0f mm3 (%d solids, valid %s); inlay body %.0f mm3 (%d solids, valid %s), pocket %.1f mm3; mark %.0f mm3 (%d letters); inlay + mark - branded clamp = %.3f mm3 (must be 0); mark overlap with the inlay body %.3f mm3 (must be 0)" % (
        plain.Volume, len(plain.Solids), plain.isValid(), inlay.Volume, len(inlay.Solids), inlay.isValid(), plain.Volume - inlay.Volume, sum(l_.Volume for l_ in mark.Solids), len(mark.Solids),
        abs(inlay.Volume + sum(l_.Volume for l_ in mark.Solids) - c.Volume), inlay.common(mark).Volume))
    print("clamp: valid %s, solids %d, volume %.0f mm3 (%.1f g at 1.3 g/cm3)" % (c.isValid(), len(c.Solids), c.Volume, c.Volume * 1.3e-3))
    tube = cyl_z(TUBE_R, 0, 0, -5.0, W + 5.0)
    print("on the tube (radius %.1f): overlap %.3f mm3; bore %.1f, closes to about %.2f when the %.1f mm split is shut (a squeeze of about %.2f mm on the tube's diameter)" % (
        TUBE_R, c.common(tube).Volume, 2 * BORE_R, 2 * BORE_R - SPLIT / math.pi, SPLIT, 2 * TUBE_R - (2 * BORE_R - SPLIT / math.pi)))
    wall_line = LINE_R_CENTRE - LINE_D / 2.0 - BORE_R
    wall_out = LINE_R_CENTRE + BOSS_R - (LINE_R_CENTRE + LINE_D / 2.0)
    print("line hole %.1f at radius %.1f: %.1f mm of wall to the bore, %.1f mm round it; the ring's outer radius %.1f, the boss reaches %.1f; ears reach Y %.1f; screw axis at Y %.1f" % (
        LINE_D, LINE_R_CENTRE, wall_line, wall_out, OUT_R, LINE_R_CENTRE + BOSS_R, -(OUT_R + EAR_DOWN), -SCREW_Y))
    # the thinnest section round the screw: head counterbore to the ear's face
    print("ears: %.1f mm of material between the counterbore's floor and the split (%.1f); nut pocket %.1f AF x %.1f deep" % (EAR_X1 - HEAD_DEPTH - EAR_X0, EAR_X0, NUT_AF, NUT_T))
    letters = [emboss_text(math.radians(deg))[0] for deg in TEXT_CENTRES]
    total = emboss_text(0.0)[1]
    ca = math.radians(90.0 - CABLE_FROM_VERTICAL)
    near_cable = Part.makeCylinder(BOSS_R + 2.5, W + 2.0, V(LINE_R_CENTRE * math.cos(ca), LINE_R_CENTRE * math.sin(ca), -1.0), V(0, 0, 1))
    near_line = Part.makeCylinder(BOSS_R + 2.5, W + 2.0, V(0.0, LINE_R_CENTRE, -1.0), V(0, 0, 1))
    print("text %s: %.1f mm long on each side (%.0f degrees), capitals %.1f high, standing %.1f proud; the +X word spans %.0f to %.0f degrees, the -X word %.0f to %.0f; "
          "overlap of the words with a zone 2.5 mm round each boss (cable, line): %.3f / %.3f mm3" % (
              TEXT, total, math.degrees(total / OUT_R), CAP_H, EMBOSS, TEXT_CENTRES[0] - math.degrees(total / OUT_R) / 2.0, TEXT_CENTRES[0] + math.degrees(total / OUT_R) / 2.0,
              TEXT_CENTRES[1] - math.degrees(total / OUT_R) / 2.0, TEXT_CENTRES[1] + math.degrees(total / OUT_R) / 2.0,
              sum(l_.common(near_cable).Volume for grp in letters for l_ in grp), sum(l_.common(near_line).Volume for grp in letters for l_ in grp)))
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("lifting_clamp")
    o = doc.addObject("Part::Feature", "lifting_clamp")
    o.Shape = c
    for name, sh in (("lifting_clamp_plain", plain), ("lifting_clamp_inlay", inlay), ("lifting_clamp_mark", mark)):    # the branding parts, for colouring and checking
        doc.addObject("Part::Feature", name).Shape = sh
    doc.recompute()
    for name, sh in (("lifting_clamp", plain), ("lifting_clamp_inlay", inlay), ("lifting_clamp_mark", mark)):          # all in the same frame (printed on the lower face, axis up), so they register when loaded together
        MeshPart.meshFromShape(Shape=sh, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False).write(os.path.join(OUT_STL, name + ".stl"))
    m = MeshPart.meshFromShape(Shape=c, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False)
    oh = sum(f.Area for f in m.Facets if f.Normal.z < -0.707 and min(q[2] for q in f.Points) > 0.05)
    print("mesh solid %s; printed on its lower face (axis up): overhang %.0f mm2 (the nut pocket's roof and the screw's holes)" % (m.isSolid(), oh))
    doc.saveAs(os.path.join(HERE, "lifting_clamp.FCStd"))


main()
