# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Lifting clamp (issue #21): a one-piece ring that clamps round a housing's acrylic tube (outer diameter 58) and carries the line the instrument is lowered on. Two are used, one on each housing, set apart along the
instrument (the further apart, the steadier it hangs), and the lines (or a bridle) go up from them.

  ring    bore 58.4 (the tube's 58 and 0.4 clear), wall 4, 14 wide. It is split at the bottom (2 mm) and the split is drawn shut by one M3 screw and nut across two ears: closing the 2 mm shrinks the bore by about 0.6, so
          it grips the tube (about 0.2 mm of squeeze). Being one piece, a screw that comes loose leaves the ring on the tube, it does not fall apart.
  line    a hole of 6 mm (for a line up to 5 mm) runs along the tube's axis through a boss at the top, close to the tube (1 mm of wall between the hole and the bore): the line lies along the housing's side.
  cables  the same boss and hole on each side (90 degrees either way from the line boss), to hold the laser and camera cables along the housing.
  screw   M3, along X through the ears, the head in a counterbore in one ear and the nut in a hex pocket in the other (the pocket is open outwards: the nut is pushed in from the side).

Frame: Z is the tube's axis (0 at the ring's lower face; the ring is printed on that face, axis up, so the filament runs round the ring and the line hole and the screw's axis are all in the layers' plane or along the build
direction: nothing overhangs but the nut pocket's roof), Y is up (the line boss at +Y, the split at -Y), X is across.

Run:  flatpak run --filesystem=<repo> --env=SPACER_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD lifting_clamp.py
Writes lifting_clamp.FCStd and ../../exports/stl/housing-spacer/lifting_clamp.stl, and prints the checks.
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
BOSS_ANGLES = (90.0, 0.0, 180.0)                         # the line boss at the top (+Y) and a cable boss on each side (+X, -X), all the same: a 6 mm hole along the tube close to it
M3_CLEAR, HEAD_R, HEAD_DEPTH = 3.6, 3.2, 3.2
NUT_AF, NUT_T = 5.9, 2.8
LINE_D = 6.0
LINE_R_CENTRE = BORE_R + 0.5                           # the hole breaks into the bore: the line lies against the tube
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
        inside = abs(r - OUT_R) < 0.05 and (a.y > 25.0 or (a.y < -25.0 and abs(a.x) > 5.0) or (abs(a.y) < 10.0 and abs(a.x) > 30.0))
        outside = abs(abs(a.x) - EAR_X1) < 1e-6 and abs(a.y + OUT_R + EAR_DOWN) < 1e-6
        if inside or outside:
            sel.append(e)
    print("fillets on %d edges" % len(sel))
    return c.makeFillet(FILLET, sel)


def chamfer_ends(c):
    """45 degree chamfer, CHAMFER mm, on the outside edges at the clamp's lower and upper faces."""
    sel = [e for e in c.Edges if all(abs(v.Point.z) < 1e-6 or abs(v.Point.z - W) < 1e-6 for v in e.Vertexes) and abs(e.BoundBox.ZLength) < 1e-6]
    print("chamfers on %d edges" % len(sel))
    return c.makeChamfer(CHAMFER, sel)


def make_clamp():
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
    return c.removeSplitter()


def main():
    c = make_clamp()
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
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("lifting_clamp")
    o = doc.addObject("Part::Feature", "lifting_clamp")
    o.Shape = c
    doc.recompute()
    m = MeshPart.meshFromShape(Shape=c, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False)
    m.write(os.path.join(OUT_STL, "lifting_clamp.stl"))
    oh = sum(f.Area for f in m.Facets if f.Normal.z < -0.707 and min(q[2] for q in f.Points) > 0.05)
    print("mesh solid %s; printed on its lower face (axis up): overhang %.0f mm2 (the nut pocket's roof and the screw's holes)" % (m.isSolid(), oh))
    doc.saveAs(os.path.join(HERE, "lifting_clamp.FCStd"))


main()
