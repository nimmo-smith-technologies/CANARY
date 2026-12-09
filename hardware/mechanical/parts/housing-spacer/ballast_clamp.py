# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Ballast clamp (optional accessory): a one-piece ring that clamps round a housing's acrylic tube (outer diameter 58), behind the lock ring, and holds hex-head bolts that point down from it. The bolts carry the ballast (nuts
on their threads) that takes the instrument from buoyant to slightly heavy, and, in the PAIR layout, their ends are feet that let the instrument stand level on a hard bottom or on deck. Two clamps are used, one on each housing,
put on with the same orientation about the tube (the cable pass is on the same side on both).

  ring    as the lifting clamp's: bore 58.4, wall 4, split 2 mm drawn shut by one M3 screw and nut across two ears. The ears and the split are at the TOP here (the bolts are at the bottom). 28 wide, to carry the bolts' bosses.
  bolts   PAIR (the default): two, each 30 degrees from the bottom (60 degrees apart), pointing radially outwards, so the feet stand 2 x R sin(30) apart and the instrument tips only after about 30 degrees of tilt. SINGLE: one,
          straight down, for ballast only (a single bolt at an angle would roll the instrument). The head sits in a hexagonal pocket opening into the bore (recessed clear of the tube, so the tube never bears on it, and held against
          turning), its shoulder on the pocket's floor; the thread passes through the floor and the boss. A flat washer and the nut draw on the boss's end face; more nuts go on the thread. The bolts do not carry the instrument:
          the weight on them is the ballast's, and, standing, the instrument's, through the clamp's wall.
  cable   one boss and hole, 45 degrees from the vertical towards +X, as the lifting clamp's: the external cable runs along the tube through it.
  lift    BALLAST_LIFT=1 adds the lifting clamp's line boss at the TOP (a 6 mm hole along the tube, for a line up to 5 mm, the same boss as lifting_clamp.py's) so that one clamp both carries the ballast and is the lift point,
          and moves the ears and the split to the side opposite the cable pass (the -X side, the M3 screw along Y), off the top, where the line's pull comes. Two of these on the housings serve a hand-lowered or towed
          instrument (no separate lifting clamp). The line's pull is carried by the grip of the ring on the tube (as the lifting clamp's); the ballast hangs from the bosses below.
  size    M12 (default) or M10 (BALLAST_BOLT=M10): the hexagon and the hole follow. BALLAST_ANGLE (default 30) is the pair's angle from the bottom; BALLAST_LAYOUT is pair or single; BALLAST_LEN is the bolt's length under the head
          (default 40 for M12, 40 for M10), used for the reference hardware and the stance figures only.

Frame: as lifting_clamp.py. Z is the tube's axis (0 at the ring's lower face, the face it is printed on, axis up), Y is up (the ears and the split at +Y, the bolts below), X is across, the cable pass towards +X.

Run:  flatpak run --filesystem=<repo> --env=SPACER_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD ballast_clamp.py
Writes ballast_clamp[suffix].FCStd (the clamp, the tube and the reference bolts, washers and nuts) and ../../exports/stl/housing-spacer/ballast_clamp[suffix].stl, and prints the checks. The suffix names a non-default
layout (_M10, _single, _35deg, _lift).
"""
import math
import os

import FreeCAD
import MeshPart
import Part

V = FreeCAD.Vector
HERE = os.environ.get("SPACER_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-spacer"))

BOLT = os.environ.get("BALLAST_BOLT", "M12")
LAYOUT = os.environ.get("BALLAST_LAYOUT", "pair")
ANGLE = float(os.environ.get("BALLAST_ANGLE", "30"))
LIFT = os.environ.get("BALLAST_LIFT", "0") not in ("", "0")
SPLIT_ROT = 90.0 if LIFT else 0.0   # the ears, split and screw are built at the top and turned by this (about Z): to the -X side in the lift variant
HARDWARE = {   # nominal ISO 4017 head and ISO 4032 nut, ISO 7089 flat washer
    "M12": dict(d=12.0, af=18.0, k=7.5, hole=12.5, washer_id=13.0, washer_od=24.0, washer_t=2.5, nut_m=10.8, spring_t=3.0),
    "M10": dict(d=10.0, af=16.0, k=6.4, hole=10.5, washer_id=10.5, washer_od=20.0, washer_t=2.0, nut_m=8.4, spring_t=2.5),
}[BOLT]
LEN = float(os.environ.get("BALLAST_LEN", "40"))
SUFFIX = ("" if BOLT == "M12" else "_" + BOLT) + ("" if LAYOUT == "pair" else "_" + LAYOUT) + ("" if abs(ANGLE - 30.0) < 1e-6 or LAYOUT != "pair" else "_%gdeg" % ANGLE) + ("_lift" if LIFT else "")

TUBE_R = 29.0                       # the acrylic tube's outer radius (as lifting_clamp.py)
BORE_R = TUBE_R + 0.2
WALL = 4.0
OUT_R = BORE_R + WALL
SPLIT = 2.0
EAR_X0, EAR_X1 = 1.0, 8.0
EAR_UP = 5.5                        # how far above the ring's outer radius the ears reach
SCREW_Y = TUBE_R + 0.2 + 4.5        # the M3 screw's axis, above the tube's axis
CHAMFER = 1.0
M3_CLEAR, HEAD_R, HEAD_DEPTH = 3.6, 3.2, 3.2
NUT_AF, NUT_T = 5.9, 2.8
CABLE_ANGLE = 45.0                  # from +X towards +Y: 45 degrees from the vertical
LINE_D = 6.0
LINE_R_CENTRE = BORE_R + 0.5
BOSS_R = LINE_D + 1.0
LINE_ANGLE = 90.0                   # the lift variant's line boss, at the top (+Y)
CHAMFER_HOLE = 1.0                  # 45 degrees at both ends of the line hole
POCKET_CLEAR = 0.4                  # added to the hexagon's width across flats
HEAD_CLEAR = 0.7                    # the pocket is this much deeper than the head: the head's top stands clear of the tube
FLOOR_T = 4.0                       # the boss behind the pocket's floor
WALL_B = 3.5                        # the boss's wall round the pocket
POCKET_AF = HARDWARE["af"] + POCKET_CLEAR
W = max(HARDWARE["washer_od"], POCKET_AF + 5.0)    # width along the tube: the flat washer's diameter (no overhang), at least a 2.5 mm wall each side of the hexagon's flats
BOSS_R_B = W / 2.0 + 0.5                           # the bolt bosses are round, a little wider than the washer and trimmed flush with the clamp's faces (a boss exactly tangent to them breaks the chamfer)
POCKET_IN = 8.0                     # the pocket's prism starts this far inside the bore's radius, so that it opens fully into the bore (the bore's curve would leave a lip at the corners if it started at the bore's radius)


def cyl_z(r, x, y, z0=-1.0, z1=W + 1.0):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def hex_prism(af, z0, z1, rot=30.0):
    """A hexagonal prism (width across flats af) along local +Z from z0 to z1; rot 30 puts the flats facing +-X."""
    rr = af / math.sqrt(3.0)
    pts = [V(rr * math.cos(math.radians(rot + 60.0 * i)), rr * math.sin(math.radians(rot + 60.0 * i)), z0) for i in range(6)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, 0, z1 - z0))


def place(shape, a_deg):
    """A shape built along local +Z (the bolt's axis, from the tube's axis outwards, local X across the tube's axis) to the bolt at the angle a_deg (from +X towards +Y), at the ring's mid-width."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)         # local Z -> X, local X -> -Z
    s.rotate(V(0, 0, 0), V(0, 0, 1), a_deg)
    s.translate(V(0, 0, W / 2.0))
    return s


def turn(shape):
    """A shape built in the 'split at the top' frame, turned to where the split is (SPLIT_ROT about Z)."""
    s = shape.copy()
    if SPLIT_ROT:
        s.rotate(V(0, 0, 0), V(0, 0, 1), SPLIT_ROT)
    return s


def unturn_pt(p):
    """A point of the finished shape in the frame where the split is at the top."""
    a = math.radians(-SPLIT_ROT)
    return V(p.x * math.cos(a) - p.y * math.sin(a), p.x * math.sin(a) + p.y * math.cos(a), p.z)


def bolt_angles():
    return (270.0 - ANGLE, 270.0 + ANGLE) if LAYOUT == "pair" else (270.0,)


POCKET_DEPTH = HARDWARE["k"] + HEAD_CLEAR
FLOOR_R = BORE_R + POCKET_DEPTH                    # radius of the pocket's floor (the head's shoulder)
END_R = FLOOR_R + FLOOR_T                          # radius of the boss's end face (the washer's)
BOLT_BOSS_R = BOSS_R_B                             # the boss's radius round the bolt's axis


def chamfer_outside(c):
    """CHAMFER mm on the whole outer perimeter of the lower and upper faces, the ears' outer top edges and the edges of the bolt bosses' end faces (the solid has no bore or holes yet, so every edge in
    those faces is on the outside)."""
    sel = []

    def add(e):
        if not any(e.isSame(q) for q in sel):
            sel.append(e)
    dirs = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in bolt_angles()]
    for e in c.Edges:
        pts = [v.Point for v in e.Vertexes]
        upts = [unturn_pt(p) for p in pts]
        bb = e.BoundBox
        if bb.ZLength < 1e-6 and (abs(bb.ZMin) < 1e-6 or abs(bb.ZMin - W) < 1e-6):
            add(e)                                                                        # the outline of the lower and upper faces
        elif len(pts) == 2 and bb.ZLength > W - 1e-3 and all(abs(p.y - (OUT_R + EAR_UP)) < 1e-6 and abs(abs(p.x) - EAR_X1) < 1e-6 for p in upts):
            add(e)                                                                        # an ear's outer top edge
        elif any(all(abs(p.x * nx + p.y * ny - END_R) < 1e-4 for p in pts) and (len(pts) == 1 or bb.ZLength > 1e-6 or abs(bb.ZMin) > 1e-6) for nx, ny in dirs):
            add(e)                                                                        # the edge of a boss's end face
    print("chamfers on %d edges" % len(sel))
    for r in (CHAMFER, 0.9, 0.8, 0.6):
        try:
            f = c.makeChamfer(r, sel)
            if f.isValid() and len(f.Solids) == 1:
                print("chamfer %.1f mm" % r)
                return f
        except Exception:
            pass
    raise RuntimeError("the chamfers failed")


def make_clamp():
    ring = cyl_z(OUT_R, 0, 0, 0.0, W)
    ca = math.radians(CABLE_ANGLE)
    cable_boss = cyl_z(BOSS_R, LINE_R_CENTRE * math.cos(ca), LINE_R_CENTRE * math.sin(ca), 0.0, W)
    ears = [turn(box(x0, x1, BORE_R + 1.0, OUT_R + EAR_UP, 0.0, W)) for x0, x1 in ((EAR_X0, EAR_X1), (-EAR_X1, -EAR_X0))]
    if LIFT:
        la = math.radians(LINE_ANGLE)
        ears.append(cyl_z(BOSS_R, LINE_R_CENTRE * math.cos(la), LINE_R_CENTRE * math.sin(la), 0.0, W))     # the line boss (fused with the ears: both are outside bodies)
    clip = box(-200.0, 200.0, -200.0, 200.0, 0.0, W)
    bosses = [place(Part.makeCylinder(BOLT_BOSS_R, END_R - (OUT_R - 6.0), V(0, 0, OUT_R - 6.0), V(0, 0, 1)), a).common(clip) for a in bolt_angles()]
    c = ring.fuse([cable_boss] + ears + bosses).removeSplitter()
    c = chamfer_outside(c)                                                              # before any hole, pocket or the split is cut
    c = c.cut(cyl_z(BORE_R, 0, 0))
    hx, hy = LINE_R_CENTRE * math.cos(ca), LINE_R_CENTRE * math.sin(ca)
    c = c.cut(cyl_z(LINE_D / 2.0, hx, hy))                                              # the cable's hole (square-edged)
    if LIFT:
        lx, ly = LINE_R_CENTRE * math.cos(math.radians(LINE_ANGLE)), LINE_R_CENTRE * math.sin(math.radians(LINE_ANGLE))
        c = c.cut(cyl_z(LINE_D / 2.0, lx, ly))                                          # the line's hole, along the tube
        for z0, dz in ((-0.1, 1.0), (W + 0.1, -1.0)):                                   # 45 degree chamfers at both ends
            c = c.cut(Part.makeCone(LINE_D / 2.0 + CHAMFER_HOLE + 0.1, LINE_D / 2.0, CHAMFER_HOLE + 0.1, V(lx, ly, z0), V(0, 0, dz)))
    c = c.cut(turn(box(-SPLIT / 2.0, SPLIT / 2.0, BORE_R - 0.5, OUT_R + EAR_UP + 1.0, -1.0, W + 1.0)))   # the split, at the top (or the -X side)
    ys, zs, out = SCREW_Y, W / 2.0, 6.0
    c = c.cut(turn(Part.makeCylinder(M3_CLEAR / 2.0, 2 * (EAR_X1 + out), V(-EAR_X1 - out, ys, zs), V(1, 0, 0))))
    c = c.cut(turn(Part.makeCylinder(HEAD_R, HEAD_DEPTH + out, V(-EAR_X1 - out, ys, zs), V(1, 0, 0))))
    ang = [math.radians(30.0 + 60.0 * i) for i in range(6)]                           # the M3 nut's pocket, open outwards, a flat towards the tube
    rr = NUT_AF / math.sqrt(3.0)
    pts = [V(EAR_X1 - NUT_T, ys + rr * math.cos(a), zs + rr * math.sin(a)) for a in ang]
    c = c.cut(turn(Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(NUT_T + out, 0, 0))))
    for a in bolt_angles():                                                             # the head's pocket (open to the bore) and the thread's hole
        c = c.cut(place(hex_prism(POCKET_AF, BORE_R - POCKET_IN, FLOOR_R), a))
        c = c.cut(place(Part.makeCylinder(HARDWARE["hole"] / 2.0, END_R + 1.0 - (FLOOR_R - 0.1), V(0, 0, FLOOR_R - 0.1), V(0, 0, 1)), a))
    return c.removeSplitter()


def make_hardware(length=None):
    """The bolts, with a flat washer, spring washer and nut each, as solids in place (reference and fit check)."""
    h = HARDWARE
    length = LEN if length is None else length
    parts = []
    for a in bolt_angles():
        head = hex_prism(h["af"], FLOOR_R - h["k"], FLOOR_R)
        shank = Part.makeCylinder(h["d"] / 2.0, length, V(0, 0, FLOOR_R), V(0, 0, 1))
        z = END_R
        washer = Part.makeCylinder(h["washer_od"] / 2.0, h["washer_t"], V(0, 0, z), V(0, 0, 1)).cut(Part.makeCylinder(h["washer_id"] / 2.0, h["washer_t"], V(0, 0, z), V(0, 0, 1)))
        z += h["washer_t"]
        spring = Part.makeCylinder(h["washer_od"] / 2.0 - 1.5, h["spring_t"], V(0, 0, z), V(0, 0, 1)).cut(Part.makeCylinder(h["washer_id"] / 2.0, h["spring_t"], V(0, 0, z), V(0, 0, 1)))
        z += h["spring_t"]
        nut = hex_prism(h["af"], z, z + h["nut_m"]).cut(Part.makeCylinder(h["d"] / 2.0, h["nut_m"], V(0, 0, z), V(0, 0, 1)))
        parts.append(place(head.fuse([shank, washer, spring, nut]), a))
    return parts


def main():
    c = make_clamp()
    hw = make_hardware()
    h = HARDWARE
    tube = cyl_z(TUBE_R, 0, 0, -5.0, W + 5.0)
    print("ballast clamp %s %s%s: valid %s, solids %d, volume %.0f mm3 (%.1f g at 1.3 g/cm3), %.1f wide, outer radius %.1f, bosses reach radius %.1f" % (
        BOLT, LAYOUT, " at %g degrees" % ANGLE if LAYOUT == "pair" else "", c.isValid(), len(c.Solids), c.Volume, c.Volume * 1.3e-3, W, OUT_R, END_R))
    print("on the tube (radius %.1f): overlap %.3f mm3; bore %.1f, closes to about %.2f with the %.1f mm split shut" % (
        TUBE_R, c.common(tube).Volume, 2 * BORE_R, 2 * BORE_R - SPLIT / math.pi, SPLIT))
    print("reference hardware (%s x %g, a flat and a spring washer and a nut each): overlap with the clamp %.3f mm3 (must be 0); with the tube %.3f mm3" % (
        BOLT, LEN, sum(c.common(p).Volume for p in hw), sum(tube.common(p).Volume for p in hw)))
    pocket = hex_prism(POCKET_AF, BORE_R - POCKET_IN, FLOOR_R)
    print("pocket clear of material (the head goes in from the bore side, the clamp off the tube): %.3f mm3 of the clamp inside its prism (must be 0)" % sum(c.common(place(pocket, a)).Volume for a in bolt_angles()))
    print("pocket %.1f across flats, %.1f deep, floor at radius %.1f; boss radius %.1f round the axis; floor %.1f thick; head top %.1f above the bore's radius (%.1f clear of the tube); washer %.1f on a face %.1f wide" % (
        POCKET_AF, POCKET_DEPTH, FLOOR_R, BOLT_BOSS_R, FLOOR_T, HEAD_CLEAR, BORE_R + HEAD_CLEAR - TUBE_R, h["washer_od"], min(2 * BOLT_BOSS_R, W)))
    if LAYOUT == "pair":
        bore = cyl_z(BORE_R, 0, 0, -5.0, W + 5.0)
        p1, p2 = [place(pocket, a).cut(bore) for a in bolt_angles()]                   # the parts of the pockets that are in the clamp's material
        print("wall between the two pockets %.2f mm (outside the bore); the bosses' ends are %.1f apart at their centres" % (p1.distToShape(p2)[0], 2 * END_R * math.sin(math.radians(ANGLE))))
    tip = FLOOR_R + LEN
    nuts_room = LEN - (END_R - FLOOR_R) - h["washer_t"] - h["spring_t"] - h["nut_m"]
    print("bolt %g long under the head: tip at radius %.1f (%.1f below the boss's face); room for %.1f mm of thread beyond the first nut, washers: %.1f mm (%.1f nuts)" % (
        LEN, tip, tip - END_R, nuts_room, nuts_room, nuts_room / h["nut_m"]))
    if LAYOUT == "pair":
        a = math.radians(ANGLE)
        print("standing on the bolt ends: axis %.1f mm above the support, feet %.1f apart across the instrument, tips at +-%.1f; tilts to about %.0f degrees before it tips (the centre of mass taken on the axis)" % (
            tip * math.cos(a), 2 * tip * math.sin(a), tip * math.sin(a), ANGLE))
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("ballast_clamp")
    doc.addObject("Part::Feature", "ballast_clamp").Shape = c
    doc.addObject("Part::Feature", "tube").Shape = tube
    for i, p in enumerate(hw):
        doc.addObject("Part::Feature", "bolt_%d" % (i + 1)).Shape = p
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "ballast_clamp%s.FCStd" % SUFFIX))
    m = MeshPart.meshFromShape(Shape=c, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False)
    m.write(os.path.join(OUT_STL, "ballast_clamp%s.stl" % SUFFIX))
    oh = sum(f.Area for f in m.Facets if f.Normal.z < -0.707 and min(q[2] for q in f.Points) > 0.05)
    print("mesh solid %s; printed on its lower face (axis up): overhang %.0f mm2 (the pockets' roofs, the holes and the nut pocket)" % (m.isSolid(), oh))


main()
