# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Holder for the on-off magnet (a 13.0 mm x 4.5 mm disc, one round face held against the tube over the reed switch): a paddle with a lanyard hole (concept B of 2026-11-29). The magnet is pressed into a
round pocket in the boss from the face that goes against the tube; the paddle's handle carries CANARY and the logo is on the boss.

Frame: Z is up; the boss's bottom face (the face with the pocket, which goes against the tube) is at Z = 0 and the top face (the branded face, what is seen when it is held) at Z = 8; X runs along the
handle from the boss's centre (0, 0); the handle is 11 wide and 6 thick (its bottom face 2 mm above the boss's).

  boss      Ø19, 8 high, with the pocket from the bottom: Ø13.3, 4.2 deep, with six crush ribs (0.6 wide, tips on Ø12.8: the 13.0 magnet squeezes each by 0.1 mm), a 0.5 x 45 degree lead-in at the mouth,
            and a Ø1.0 vent hole through the back wall, 5.8 mm to the right of the centre (clear of the logo). The 4.5 mm magnet then stands 0.3 mm proud of the boss, so it touches the tube, not the plastic.
  handle    from the boss to X = 46, 11 wide, 6 thick, its end a full round (r 5.5) with the lanyard hole, Ø4.5, through it at X = 40.5.
  branding  the logo's mark on the boss's top (placed so that the dot's edge and the tips of the trailing arcs are equally far from the boss's rim) and CANARY along the handle, each as a separate solid (the MARK) that is flush with the top face and 1.0 mm deep in a pocket of the body (the INLAY body): print the
            plain body for no branding, or the inlay body and the mark together (the mark in a second colour). The lettering reads along +X seen from above (from the top face).

Print with the top (branded) face on the bed, the pocket opening up (the print copies are turned over that way: the pocket is then a round hole with its axis vertical, which prints best; the mark
is the first layers). The press fit is the first thing to tune: print FIT TEST (a plate with three pockets, rib tips on Ø12.7, 12.8 and 12.9) and use the one that holds the magnet firmly but lets it be pressed in by hand.

Run:  flatpak run --filesystem=<repo> --env=MH_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD magnet_holder.py
Writes magnet_holder.FCStd and the STL files (magnet_holder, _inlay, _mark, _fit_test) into ../../exports/stl/magnet-holder/ (print copies in print/), and prints the checks.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MH_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "magnet-holder"))
SPD = os.environ.get("SPACER_DIR") or os.path.normpath(os.path.join(HERE, "..", "housing-spacer"))
FONT = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"          # inside the FreeCAD flatpak

_h = {"__name__": "hs"}
os.environ["SPACER_DIR"] = SPD
exec(compile(open(os.path.join(SPD, "housing_spacer.py")).read().rsplit("\nmain()", 1)[0] + "\n", "housing_spacer.py", "exec"), _h)

# ---- the magnet and its pocket -----------------------------------------------------------------------------------------------
MAG_D, MAG_T = 13.0, 4.5
POCKET_D, POCKET_DEPTH = 13.3, 4.2
RIB_TIP_D = float(os.environ.get("MH_RIB_TIP", "12.8"))        # the circle through the ribs' tips
RIB_W, RIB_N = 0.6, 6
LEAD_IN = 0.5
VENT_D = 1.0
VENT_XY = (float(os.environ.get("MH_VENT_X", "5.8")), 0.0)         # the vent hole's place in the back wall: to the right of the logo's mark, inside the pocket (its radius 6.65) clear of the ribs (at 30, 90, 150 ... degrees)
PROUD = MAG_T - POCKET_DEPTH

# ---- the holder -----------------------------------------------------------------------------------------------------------------
BOSS_D, BOSS_H = 19.0, 8.0
HANDLE_W, HANDLE_T, HANDLE_END = 11.0, 6.0, 46.0
HOLE_D = 4.5
HOLE_X = HANDLE_END - HANDLE_W / 2.0                           # the lanyard hole's centre, at the centre of the handle's round end: 40.5
CHAMFER = 0.5                                                  # on the boss's bottom outer edge
INLAY_DEPTH = 1.0
LOGO_SCALE = 0.3
TEXT = "CANARY"
CAP_H, LETTER_GAP = 3.5, 0.8
TEXT_X = (12.2 + 35.9) / 2.0                                   # centre of the word along the handle: between the boss and the lanyard hole


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl(r, z0, z1, x=0.0, y=0.0):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def make_plain(with_hole=True):
    """The body with the pocket, the vent and the lanyard hole, without branding."""
    boss = cyl(BOSS_D / 2.0, 0.0, BOSS_H)
    end_x = HANDLE_END - HANDLE_W / 2.0
    handle = box(0.0, end_x, -HANDLE_W / 2.0, HANDLE_W / 2.0, BOSS_H - HANDLE_T, BOSS_H).fuse(cyl(HANDLE_W / 2.0, BOSS_H - HANDLE_T, BOSS_H, end_x, 0.0))
    s = boss.fuse(handle).removeSplitter()
    try:                                                         # the boss's bottom outer edge
        edges = [e for e in s.Edges if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - BOSS_D / 2.0) < 1e-6 and abs(e.Vertexes[0].Point.z) < 1e-6]
        if edges:
            s = s.makeChamfer(CHAMFER, edges)
    except Exception:
        pass
    s = s.cut(pocket_void())
    if with_hole:
        s = s.cut(cyl(HOLE_D / 2.0, -1.0, BOSS_H + 1.0, HOLE_X, 0.0))
    return s.removeSplitter()


def pocket_void(rib_tip=None, x=0.0, y=0.0, z0=0.0, depth=POCKET_DEPTH, vent_to=BOSS_H + 1.0, vent_at=None):
    """The pocket as a solid to cut: the round pocket, its lead-in, the vent, less the six ribs (which stay as material)."""
    rib_tip = RIB_TIP_D if rib_tip is None else rib_tip
    void = cyl(POCKET_D / 2.0, z0 - 1.0, z0 + depth, x, y)
    void = void.fuse(Part.makeCone(POCKET_D / 2.0 + LEAD_IN, POCKET_D / 2.0, LEAD_IN, V(x, y, z0), V(0, 0, 1)))
    vx, vy = (VENT_XY if vent_at is None else vent_at)
    void = void.fuse(cyl(VENT_D / 2.0, z0 + depth - 0.5, vent_to, x + vx, y + vy))
    for i in range(RIB_N):
        ang = math.radians(360.0 / RIB_N * i + 30.0)
        r0, r1 = POCKET_D / 2.0 + 0.15, rib_tip / 2.0
        rib = box(r1, r0, -RIB_W / 2.0, RIB_W / 2.0, z0 + LEAD_IN, z0 + depth + 0.01)
        rib.rotate(V(0, 0, 0), V(0, 0, 1), math.degrees(ang))
        rib.translate(V(x, y, 0))
        void = void.cut(rib)
    return void


def letter_face(ch, size):
    wires = [Part.Face(w) for w in Part.makeWireString(ch, FONT, size, 0)[0]]
    wires.sort(key=lambda f: -f.Area)
    face = wires[0]
    for hole in wires[1:]:
        face = face.cut(hole)
    return face


def make_mark():
    """The logo's mark on the boss's top and CANARY on the handle, flush with the top face and INLAY_DEPTH deep."""
    solids = []
    umax = (_h["LOGO_CLIP_X"] - _h["LOGO_CENTRE"][0]) * LOGO_SCALE
    faces = _h["logo_faces"](LOGO_SCALE)
    clipped = []
    for f in faces:
        sol = f.extrude(V(0, 0, INLAY_DEPTH)).common(box(-100.0, umax, -100.0, 100.0, -1.0, INLAY_DEPTH + 1.0))
        clipped.append(sol)
    pts = [p for sol in clipped for p in sol.tessellate(0.02)[0]]                 # the drawn part's true extent (the solids' bounding boxes are looser round the arcs)
    bb = type("BB", (), dict(XMin=min(p.x for p in pts), XMax=max(p.x for p in pts), YMin=min(p.y for p in pts), YMax=max(p.y for p in pts)))
    bb.XLength, bb.YLength = bb.XMax - bb.XMin, bb.YMax - bb.YMin
    # place the mark along X so that the dot's left edge and the tips of the trailing arcs are the same distance from the boss's rim (the arcs' farthest points from the centre, and the dot's
    # left edge, are at the same radius): the ink's centre is then not at the boss's centre, but its two ends are balanced inside the circle
    parts = [sol for sh in clipped for sol in sh.Solids]
    dot = min(parts, key=lambda sol: sol.BoundBox.XMax)                           # the dot: the part furthest to the left
    arcs = [sol for sol in parts if sol is not dot]
    dot_left = min(q.x for q in dot.tessellate(0.02)[0])
    arc_pts = [(q.x, q.y) for sol in arcs for q in sol.tessellate(0.02)[0]]

    def imbalance(shift):
        return max(math.hypot(x + shift, y) for x, y in arc_pts) - abs(dot_left + shift)
    lo, hi = -6.0, 3.0                                                            # the imbalance falls as the mark moves left (the dot goes out, the arcs' tips come in): find where it is zero
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if imbalance(mid) > 0:
            hi = mid
        else:
            lo = mid
    dx, dy = (lo + hi) / 2.0, 0.0
    global LOGO_SHIFT_X, LOGO_RIM_GAP
    LOGO_SHIFT_X = dx
    LOGO_RIM_GAP = BOSS_D / 2.0 - abs(dot_left + dx)                              # the distance of the dot's edge (and of the arcs' tips) from the rim
    for sol in clipped:
        sol.translate(V(dx, dy, BOSS_H - INLAY_DEPTH))
        solids.append(sol)
    size = 10.0 * CAP_H / letter_face("A", 10.0).BoundBox.YLength
    letters = [letter_face(ch, size) for ch in TEXT]
    widths = [f.BoundBox.XLength for f in letters]
    total = sum(widths) + LETTER_GAP * (len(TEXT) - 1)
    u = TEXT_X - total / 2.0
    for f, w in zip(letters, widths):
        b = f.BoundBox
        g = f.translated(V(u - b.XMin, -CAP_H / 2.0, 0))
        sol = g.extrude(V(0, 0, INLAY_DEPTH))
        sol.translate(V(0, 0, BOSS_H - INLAY_DEPTH))
        solids.append(sol)
        u += w + LETTER_GAP
    solids = [sol.cut(cyl(VENT_D / 2.0, 0.0, BOSS_H + 1.0, VENT_XY[0], VENT_XY[1])) for sol in solids]         # the vent stays open if the mark is ever near it
    return Part.makeCompound(solids), total, (bb.XLength, bb.YLength)


def make_magnet():
    return cyl(MAG_D / 2.0, -PROUD, POCKET_DEPTH)


def make_fit_test():
    """A plate with three pockets, rib tips on 12.7, 12.8 and 12.9, with the tips' diameters engraved beside each; the plate is 8 thick like the boss."""
    tips = (12.7, 12.8, 12.9)
    pitch, w = 22.0, 26.0
    plate = box(-pitch / 2.0 - 1.0, pitch * 2 + pitch / 2.0 + 1.0, -w / 2.0, w / 2.0, 0.0, BOSS_H)
    for i, tip in enumerate(tips):
        plate = plate.cut(pocket_void(rib_tip=tip, x=i * pitch, y=2.0, vent_at=(0.0, 0.0)))
    # the engraved labels, on the pocket's face (Z = 0)... engraved from the bottom face, so they read when the plate is turned over for printing
    size = 10.0 * 2.2 / letter_face("0", 10.0).BoundBox.YLength
    for i, tip in enumerate(tips):
        label = "%.1f" % tip
        faces = [letter_face(ch, size) for ch in label]
        total = sum(f.BoundBox.XLength for f in faces) + 0.4 * (len(label) - 1)
        u = i * pitch - total / 2.0
        for f in faces:
            b = f.BoundBox
            g = f.translated(V(u - b.XMin, -w / 2.0 + 2.2, 0)).extrude(V(0, 0, 0.5))
            g.translate(V(0, 0, -0.01))
            plate = plate.cut(g)
            u += b.XLength + 0.4
    return plate.removeSplitter()


def to_print(shape, ref=None):
    """Turned over about the X axis (the top face down), on the bed. Returns (shape, offset): pass the offset back to give the parts of one holder the same placement."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)
    if ref is None:
        bb = s.BoundBox
        ref = V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin)
    s.translate(ref)
    return s, ref


def vol(a, b):
    return a.common(b).Volume


def main():
    plain = make_plain()
    mark, word_len, logo_size = make_mark()
    inlay = plain.cut(mark)
    mag = make_magnet()
    fit = make_fit_test()
    for n, sh in (("plain", plain), ("inlay", inlay), ("fit test", fit)):
        assert sh.isValid() and len(sh.Solids) == 1, n
    bb = plain.BoundBox
    print("holder: X %.1f to %.1f, Y %.1f to %.1f, Z %.1f to %.1f; volume %.0f mm3 (%.1f g at 1.27 g/cm3)" % (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax, plain.Volume, plain.Volume * 1.27e-3))
    print("magnet %.1f x %.1f in the pocket (%.1f deep, ribs on %.2f): the magnet stands %.2f mm proud; overlap with the body %.2f mm3 (the ribs' squeeze: %d ribs, 0.1 mm each)" % (
        MAG_D, MAG_T, POCKET_DEPTH, RIB_TIP_D, PROUD, vol(plain, mag), RIB_N))
    wall = BOSS_D / 2.0 - POCKET_D / 2.0
    print("walls: round the pocket %.2f mm, back wall %.2f mm (vent %.1f), round the lanyard hole %.2f mm, handle %.1f wide x %.1f thick" % (
        wall, BOSS_H - POCKET_DEPTH, VENT_D, HANDLE_W / 2.0 - HOLE_D / 2.0, HANDLE_W, HANDLE_T))
    print("branding: the mark %.1f x %.1f mm on the boss (boss %.0f), CANARY %.1f mm long along the handle X %.1f to %.1f (the lanyard hole starts at %.1f); inlay + mark - plain = %.3f mm3 (must be 0); mark overlap with the inlay %.3f mm3" % (
        logo_size[0], logo_size[1], BOSS_D, word_len, TEXT_X - word_len / 2.0, TEXT_X + word_len / 2.0, HOLE_X - HOLE_D / 2.0,
        abs(inlay.Volume + sum(s.Volume for s in mark.Solids) - plain.Volume), vol(inlay, mark)))
    logo_solids = mark.Solids[:-len(TEXT)]
    tp = [q for sol in logo_solids for q in sol.tessellate(0.02)[0]]
    lb = type("BB", (), dict(XMin=min(q.x for q in tp), XMax=max(q.x for q in tp), YMin=min(q.y for q in tp), YMax=max(q.y for q in tp)))
    print("logo placed %.2f mm from the boss's centre line along X; the dot's edge and the arcs' tips are %.2f mm from the rim" % (LOGO_SHIFT_X, LOGO_RIM_GAP))
    print("lanyard hole to the text: %.2f mm; logo mark: its extent X %.2f to %.2f, Y %.2f to %.2f; vent hole at (%.1f, %.1f): %.2f mm from the mark, %.2f mm inside the pocket's wall" % (
        min(cyl(HOLE_D / 2.0, 0, BOSS_H, HOLE_X, 0).distToShape(s)[0] for s in mark.Solids), lb.XMin, lb.XMax, lb.YMin, lb.YMax, VENT_XY[0], VENT_XY[1],
        min(cyl(VENT_D / 2.0, 0, BOSS_H, VENT_XY[0], VENT_XY[1]).distToShape(s)[0] for s in logo_solids), POCKET_D / 2.0 - math.hypot(*VENT_XY) - VENT_D / 2.0))
    doc = FreeCAD.newDocument("magnet_holder")
    for name, sh in (("holder", plain), ("holder_inlay", inlay), ("mark", mark), ("magnet", mag), ("fit_test", fit)):
        doc.addObject("Part::Feature", name).Shape = sh
    doc.recompute()
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    _, ref = to_print(plain)
    for stem, sh in (("magnet_holder", plain), ("magnet_holder_inlay", inlay), ("magnet_holder_mark", mark)):
        for fn, shape in ((os.path.join(OUT_STL, stem + ".stl"), sh), (os.path.join(OUT_STL, "print", stem + "_print.stl"), to_print(sh, ref)[0])):
            o = doc.addObject("Part::Feature", "tmp")
            o.Shape = shape
            Mesh.export([o], fn)
            doc.removeObject(o.Name)
    for fn, shape in ((os.path.join(OUT_STL, "magnet_holder_fit_test.stl"), fit), (os.path.join(OUT_STL, "print", "magnet_holder_fit_test_print.stl"), to_print(fit)[0])):
        o = doc.addObject("Part::Feature", "tmp")
        o.Shape = shape
        Mesh.export([o], fn)
        doc.removeObject(o.Name)
    m = Mesh.Mesh(os.path.join(OUT_STL, "print", "magnet_holder_print.stl"))
    pb = to_print(plain)[0].BoundBox
    print("print copy %.1f x %.1f x %.1f mm, top face down, pocket up; mesh solid=%s facets=%d" % (pb.XLength, pb.YLength, pb.ZLength, m.isSolid(), m.CountFacets))
    doc.saveAs(os.path.join(HERE, "magnet_holder.FCStd"))


main()
