# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Housing spacer (issue #21): the external frame that holds the laser and camera housings rigidly facing each other across the sample volume. Two identical SPINES (one each side of the beam, along
the flange lugs) and two identical LOCK RINGS. Parametric: GAP is the distance between the windows' outer faces (50 mm for the instrument; a longer spine suits clearer water).
Replaces the first designs (housing_spacer_simple_50mm and housing_spacer_lock_ring; never printed), which are no longer in the repository. New here: two spines, one each side; the ring
encloses the spines' threads from behind and does not bear on the flange, so it has to pass only the tube (radius 29.5) and the rear flange (31.75).

Frame: Z is the housings' axis, 0 at the LEFT window's outer face and +Z towards the right window (the other is at Z = GAP). The spine shown is the one at +X; the one at -X is the same part turned
180 degrees about Z. Y is along the flange lugs' width (the lugs are horizontal, along X; the spines are horizontal and the sample volume is open above and below).

Flange (read from the vendor CAD, as in test-jigs/flange_trough.py): window 6.35 thick on the flange's face; collar radius 29.0, 7.9 long (behind the window); two lugs on the window side of the collar, reach
31.75, 14.2 wide, 6.0 thick; the acrylic tube (radius 29.5, from the assembly) starts behind the collar.

SPINE  a strap between the windows (X from R_IN to R_OUT, never closer to the axis than X_FLAT at its tips), with at each end a socket that the flange's collar and lug slide into sideways (towards the axis):
       the socket's front wall (at the lug's front face) sets the spacing, the wall behind the lug (the hook) stops the flange being drawn back, and the slot holds it against rotation and sliding along Y.
       Behind the socket the wall carries a two-start external thread (lead 10, 45 degree flanks, so that it prints without support), 15 mm long, for the lock ring. The external cable between the housings runs
       inside the lock rings (between the tube and the ring's bore, where the spine does not reach) and along the strap's top edge (its +Y face); two tie slots (3.0 x 1.6, through the strap, near that edge, one each side of the mark)
       hold it. The strap is plain otherwise (no groove). Because the slots are on the +Y edge only, the spine that carries the cable goes on with its slots up; the other spine is the same part.
       The strap's outer face is a plain cylinder about the axis (it bowed out by CROWN_H at mid-span until 2026-11-26, set to 0 on request) with the CANARY mark let into it flush (a separate solid since 2026-11-27, 1 mm deep in a pocket of the strap; it stood 0.7 proud until 2026-11-28), and its two long outer corners are
       filleted (styling options E2 of 2026-11-24, reports/spacer-styling-options_2026-11-24). A smooth round recess along the middle of the top face, the whole length of the spine (through the threads, open at both ends), cradles the
       cable (it lies at the tube's radius, 45 degrees from the vertical, the direction of the face's middle) and lets the ties hold it. The spine at the other side is the same part turned 180 degrees about the vertical (Y) axis: the tie slots, recess and mark stay on top and upright.
RING   a sleeve with the matching internal thread, put on each housing from behind (it passes the tube and the rear flange), then screwed forward over the two spines' threads: it holds the spines
       on the lugs. Its front face stops on the spines' plain wall. The outside is a cone, larger at the front like the thread (so the wall stays thick where the thread squeezes the spines and the
       taper shows which way it goes on), but plain (a cylinder) over the first FLAT_L mm from the front, with a rounded back edge and 36 fine grip flutes parallel to the cone (and to the axis over the plain part). The teeth are flattened (CREST_UP) and the flank clearance is CLR_AX (the first print, with sharp
       teeth and 0.3, stopped at about half the travel).

Run:  flatpak run --filesystem=<repo> --env=SPACER_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD housing_spacer.py
Writes housing_spacer.FCStd (spines, rings and the flange/tube envelopes in place) and housing_spine.stl (plain, no mark), housing_spine_inlay.stl + housing_spine_mark.stl (the branded spine as two parts that fit together: the mark can be printed in another colour), lock_ring.stl into ../../exports/stl/housing-spacer/ (print copies in print/: the spine on its
side, the ring flat), and prints the fit checks.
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

# ---- what the spacer holds (vendor CAD) ---------------------------------------------------------------------------------------------
GAP = float(os.environ.get("SPACER_GAP", "50"))   # between the windows' outer faces (50 for the instrument; SPACER_GAP=25 writes the 25 mm spine's files, with a _25mm suffix (SPACER_GAP=12.5: _12.5mm), and no ring: the ring is the same)
SUFFIX = "" if abs(GAP - 50.0) < 1e-6 else "_%gmm" % GAP
WIN_T, WIN_R = 6.35, 29.0           # window: thickness, radius
COLLAR_R, COLLAR_L = 29.0, 7.9      # behind the window
LUG_R, LUG_HALF, LUG_T = 31.75, 7.1, 6.0
TUBE_R = 29.0                       # the acrylic tube's outer radius: the same as the flange's collar (Alex, 2026-11-23; the assembly's tube model measures 29.5: to be checked on a real tube)
SCREW_RC, SCREW_N = 25.4, 6        # the window's six screws (pilot holes of 1.8 mm in the flange's face, on this radius, every 60 degrees from the +Y axis: two under each spine)
HEAD_R, HEAD_H = 1.85, 2.5         # their socket heads: diameter 3.7 (measured, Alex 2026-12-03); the height of 2.5 mm standing on the window's face is still an ASSUMED envelope: to be measured
LUG_FRONT = -WIN_T                  # Z of the lug's front face (the flange's face)
LUG_REAR = LUG_FRONT - LUG_T
COLLAR_REAR = LUG_FRONT - COLLAR_L

# ---- the spine ----------------------------------------------------------------------------------------------------------------------
R_OUT = 36.0                        # outer radius of the strap's ends and the thread's major radius
CROWN_H = 0.0                       # the strap's outer face bowed out by this much at mid-span (2.2 mm for the 50 mm spine) until 2026-11-26: removed on request (0 = a plain cylinder)
CROWN_HALF = GAP / 2.0 - 1.0        # half the length over which it rises (it starts 1 mm from each window's plane)
STRAP_FILLET = 3.5                  # the strap's two long outer corners
R_IN = 25.0                         # the strap's inner arc (the beam and the sample volume are inside it)
X_FLAT = 20.0                       # the strap's tips: nothing closer to the axis than this
Y_HALF = 23.0                       # half-width of the strap
FIT_R = 0.25                        # radial clearance on the collar and window
FIT_TUBE = 0.25                     # clearance on the tube (the same bore as the collar's: one diameter all the way back)
FIT_LUG_W, FIT_LUG_R, FIT_LUG_Z = 0.25, 0.3, 0.3
LUG_OFFSET = 0.2                    # the lug's pocket is its true outline (below) grown by this
POCKET_R, POCKET_DEPTH = 3.5, 3.5   # relief pockets in the strap's end face over those heads (diameter 7, to 3.5 mm beyond the strap's end face)
WIN_GAP = 0.4                       # the strap's inner part stops this far from the window's face
THREAD_L = 15.0                     # thread length behind the plain wall
PLAIN_END = COLLAR_REAR - 1.0       # the plain wall (radius R_OUT) ends here: the ring's front stop (the ring starts at -15.25 with the numbers above)
LEAD, STARTS = 10.0, 2
THREAD_PHASE = PLAIN_END - 5.0       # Z of a ridge's centre on the +X axis (the ring is modelled screwed on to this phase); two-start so that the ring fits both spines at any angle
T_MAJOR, T_MINOR = R_OUT, R_OUT - 1.6
RIDGE_TOP = 0.95                    # flat width of a ridge's crest; the 45 degree flanks give a base of RIDGE_TOP + 2 x depth (kept inside the 5 mm pitch of each start)
CLR_AX, CLR_RAD = 0.45, 0.35        # ring's thread clearances (axial 0.3 to 0.45 on 2026-11-24: the first print stopped at about half the travel)
CREST_UP = 0.4                      # the ring's teeth are flattened: its bore is this much larger than the thread's root cone (with 45 degree flanks the tooth's crest is 0.85 - 2 x CLR_AX wide when sharp, which the larger clearance would close; this leaves a 0.75 mm flat and a radial clearance on the spine's root)
TIE_Y, TIE_Z, TIE_T = 16.5, 3.0, 1.6  # single tie slots through the strap near its top (+Y) edge, below the cable recess: centre height (the edge is at Y_HALF 23), length along Z, width along Y
TIE_CLEAR = 1.5                     # a slot's clear distance from the mark
LOGO_LEN = 30.0                     # the embossed mark's length along the spine (the logo's visible 35 units at EMB_SCALE)
CABLE_D = 4.6                       # the external cable's diameter, ASSUMED (the Blue Robotics Ping cable, 4 x 24 AWG): to be measured
REC_ANGLE = 45.0                    # the cable's line, from the vertical towards the spine: the direction of the middle of the top face (X 23, Y 23). The cable lies against the tube there (radius TUBE_R + d/2)
REC_R = CABLE_D / 2.0 + 0.15        # the recess's radius: the cable and 0.15 mm
INLAY_DEPTH = 1.0                   # the mark is a separate solid that also fills a pocket this deep in the strap (the inlay body): no gap, so a two-colour print joins the colours over 1 mm of depth
EMB_H, EMB_SCALE = 0.0, 0.85        # the CANARY mark on the outer face: how far it stands proud (0 = flush with the strap, from 2026-11-28; 0.7 before) and its size (the logo's 64-unit box x this, in mm)

# ---- the ring -----------------------------------------------------------------------------------------------------------------------
RING_L = THREAD_L
FLAT_L = 6.0                        # the ring's outside is a cylinder over this much of its length from the front (the wide end), so that the front is a few mm narrower
RING_FRONT, RING_BACK, RING_BACK_ROUND, RING_FRONT_CHAMFER = 41.5, 39.0, 3.0, 0.6   # the ring's outside is a cone, larger at the front like its thread (the wall stays thick where the thread squeezes the spines), with a rounded back edge
FLUTES, FLUTE_R, FLUTE_DEPTH = 36, 0.9, 0.55         # fine grip flutes parallel to that cone
TAPER_DEG = 3.0                     # the threads are conical, larger towards the flange: as the ring is screwed on it squeezes the spines in against the collar and the lugs
SEAT_INT = 0.30                     # the ring's cone is this much tighter than the spine's at the ring's stop (radial interference at the seat: it has to close the spine's 0.25 mm fit on the collar and then preload it; interference only over the last 5.7 mm of the 15 mm travel, so the first 9.3 mm are free; 0.35 (8.3 mm free) stuck at about half the travel on the first print)
TAPER = math.tan(math.radians(TAPER_DEG))


def cyl(r, z0, z1):
    return Part.makeCylinder(r, z1 - z0, V(0, 0, z0), V(0, 0, 1))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_at(r, x, y, z0, z1):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def screw_angles():
    return [math.radians(90.0 + 60.0 * k) for k in range(SCREW_N)]


def sector(z0, z1, r):
    """The strap's plan (x >= X_FLAT, |y| <= Y_HALF, inside radius r) extruded from z0 to z1."""
    return cyl(r, z0, z1).common(box(X_FLAT, r + 1.0, -Y_HALF, Y_HALF, z0, z1))


def helical(profile_pts, r_ref, z0, z1, phase):
    """A two-start conical helical solid: the profile (r, z) points (radii as at the front, Z = PLAIN_END) swept round radius r_ref with lead LEAD, the radius falling TAPER per mm towards the rear; ridge centres at Z = phase on
    the +X axis (and every LEAD/STARTS from there), cut off to z0..z1."""
    n = int(math.ceil((phase - z0) / LEAD)) + 1
    zs = phase - n * LEAD
    dr = -TAPER * (PLAIN_END - zs)
    h = Part.makeHelix(LEAD, (z1 - zs) + LEAD, r_ref + dr, TAPER_DEG)
    wire = Part.makePolygon([V(r + dr, 0, z) for r, z in profile_pts] + [V(profile_pts[0][0] + dr, 0, profile_pts[0][1])])
    one = Part.Wire(h).makePipeShell([wire], True, True)
    one.translate(V(0, 0, zs))
    parts = [one]
    for k in range(1, STARTS):
        c = one.copy()
        c.rotate(V(0, 0, 0), V(0, 0, 1), 360.0 * k / STARTS)
        parts.append(c)
    s = parts[0]
    if len(parts) > 1:
        s = s.fuse(parts[1:])
    return s.common(cyl(r_ref + 10.0, z0, z1))


def cone_z(r_front, z0, z1):
    """A cone round the axis from z0 to z1 whose radius is r_front at Z = PLAIN_END and falls TAPER per mm towards the rear."""
    return Part.makeCone(r_front - TAPER * (PLAIN_END - z0), r_front - TAPER * (PLAIN_END - z1), z1 - z0, V(0, 0, z0), V(0, 0, 1))


def cone_sector(z0, z1, r_front):
    return cone_z(r_front, z0, z1).common(box(X_FLAT, r_front + 2.0, -Y_HALF, Y_HALF, z0, z1))


def lug_outline():
    """The lug's plan outline from the vendor CAD (BR-102922-998 Rev 5, sliced at the lug's mid-thickness), the +X lug, as a face: the collar circle (r 29.0) at (27.56, +-9.04), concave R3 fillets
    (centres (30.41, +-9.97)) into a flank that narrows outwards (from (28.85, +-7.41) to (30.00, +-6.71)), convex R3 corners (centres (28.45, +-4.14)) onto the outer arc R31.75. Closed inside the collar by a chord."""
    def arc(c, r, a, b):                                  # a short arc through its midpoint
        a0, a1 = math.atan2(a[1] - c[1], a[0] - c[0]), math.atan2(b[1] - c[1], b[0] - c[0])
        d = (a1 - a0 + math.pi) % (2.0 * math.pi) - math.pi
        am = a0 + d / 2.0
        return Part.Arc(V(a[0], a[1], 0), V(c[0] + r * math.cos(am), c[1] + r * math.sin(am), 0), V(b[0], b[1], 0)).toShape()
    def line(a, b):
        return Part.makeLine(V(a[0], a[1], 0), V(b[0], b[1], 0))
    e = []
    for sg in (-1.0, 1.0):                                # lower half (sg -1) from the chord up, upper half back
        pass
    p = lambda x, y: (x, y)
    edges = [
        line((24.0, -9.04), (27.56, -9.04)),
        arc((30.41, -9.97), 3.0, (27.56, -9.04), (28.85, -7.41)),
        line((28.85, -7.41), (30.00, -6.71)),
        arc((28.45, -4.14), 3.0, (30.00, -6.71), (31.42, -4.58)),
        arc((0.0, 0.0), 31.75, (31.42, -4.58), (31.75, 0.0)),
        arc((0.0, 0.0), 31.75, (31.75, 0.0), (31.42, 4.58)),
        arc((28.45, 4.14), 3.0, (31.42, 4.58), (30.00, 6.71)),
        line((30.00, 6.71), (28.85, 7.41)),
        arc((30.41, 9.97), 3.0, (28.85, 7.41), (27.56, 9.04)),
        line((27.56, 9.04), (24.0, 9.04)),
        line((24.0, 9.04), (24.0, -9.04)),
    ]
    return Part.Face(Part.Wire(edges))


def lug_pocket():
    """The pocket for a lug: its outline grown by LUG_OFFSET, from a little behind the lug to its front face. It opens inward (towards the axis, the way the spine goes on)."""
    f = lug_outline().makeOffset2D(LUG_OFFSET, 0, False, False, True)
    f.translate(V(0, 0, LUG_REAR - FIT_LUG_Z))
    return f.extrude(V(0, 0, LUG_FRONT - (LUG_REAR - FIT_LUG_Z)))


def strap_body(z0, z1):
    """The strap's plain prism from z0 to z1 (z1 is the mid-span plane), bowed out by CROWN_H over its last CROWN_HALF as a surface of revolution (a circular arc in section), with the two long outer corners filleted."""
    zc, h, lh = z1, CROWN_H, CROWN_HALF
    if h <= 0.0:                                                                     # no bulge: a plain cylinder
        body = cyl(R_OUT, z0, z1).common(box(X_FLAT, R_OUT + 1.0, -Y_HALF, Y_HALF, z0, z1))
        edges = [e for e in body.Edges if len(e.Vertexes) == 2 and all(abs(abs(v.Point.y) - Y_HALF) < 1e-6 for v in e.Vertexes) and e.BoundBox.ZLength > 10.0 and e.Vertexes[0].Point.x > X_FLAT + 1.0]
        for r in (STRAP_FILLET, STRAP_FILLET * 0.8, STRAP_FILLET * 0.6):
            try:
                f = body.makeFillet(r, edges)
                if f.isValid() and len(f.Solids) == 1:
                    return f
            except Exception:
                pass
        return body
    rc = (lh * lh + h * h) / (2.0 * h)
    zm = zc - lh / 2.0
    rm = R_OUT + h - (rc - math.sqrt(rc * rc - (lh / 2.0) ** 2))
    prof = Part.Wire([
        Part.makeLine(V(0, 0, z0), V(R_OUT, 0, z0)),
        Part.makeLine(V(R_OUT, 0, z0), V(R_OUT, 0, zc - lh)),
        Part.Arc(V(R_OUT, 0, zc - lh), V(rm, 0, zm), V(R_OUT + h, 0, zc)).toShape(),
        Part.makeLine(V(R_OUT + h, 0, zc), V(0, 0, zc)),
        Part.makeLine(V(0, 0, zc), V(0, 0, z0)),
    ])
    rev = Part.Face(prof).revolve(V(0, 0, 0), V(0, 0, 1), 360.0)
    body = rev.common(box(X_FLAT, R_OUT + h + 1.0, -Y_HALF, Y_HALF, z0, z1))
    edges = [e for e in body.Edges if len(e.Vertexes) == 2 and all(abs(abs(v.Point.y) - Y_HALF) < 1e-6 for v in e.Vertexes) and e.BoundBox.ZLength > 10.0]
    for r in (STRAP_FILLET, STRAP_FILLET * 0.8, STRAP_FILLET * 0.6):
        try:
            f = body.makeFillet(r, edges)
            if f.isValid() and len(f.Solids) == 1:
                return f
        except Exception:
            pass
    return body


def spine_half(pockets=True):
    z_mid = GAP / 2.0
    z_th0 = PLAIN_END - THREAD_L
    body = strap_body(PLAIN_END, z_mid)
    core = cone_sector(z_th0, PLAIN_END, T_MINOR)
    depth = T_MAJOR - T_MINOR
    base = T_MINOR - 0.1
    hw_base = RIDGE_TOP / 2.0 + (T_MAJOR - base)
    ridge = helical([(base, -hw_base), (base, hw_base), (T_MAJOR, RIDGE_TOP / 2.0), (T_MAJOR, -RIDGE_TOP / 2.0)], base, z_th0, PLAIN_END, THREAD_PHASE)
    thr = core.fuse(ridge.common(cone_sector(z_th0, PLAIN_END, T_MAJOR + 0.6)))
    s = body.fuse(thr)
    # the socket and the clearances
    s = s.cut(cyl(TUBE_R + FIT_TUBE, z_th0 - 1.0, COLLAR_REAR))
    s = s.cut(cyl(COLLAR_R + FIT_R, COLLAR_REAR, WIN_GAP))
    s = s.cut(cyl(R_IN, WIN_GAP, z_mid + 0.1))
    s = s.cut(lug_pocket())                                                                                                 # the lug's true outline (vendor CAD) with a small clearance; closed outside
    if pockets:
        for a in screw_angles():
            if math.cos(a) > 0.3:
                s = s.cut(cyl_at(POCKET_R, SCREW_RC * math.cos(a), SCREW_RC * math.sin(a), -1.0, WIN_GAP + POCKET_DEPTH))
    return s


def soften_inner_face(s, r=2.0):
    """Fillet the outer boundary of the inner arc face (radius R_IN): its two long edges (where it meets the flat tips) and its ends at the windows."""
    faces = [f for f in s.Faces if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - R_IN) < 1e-3 and f.Area > 200.0]
    if not faces:
        return s
    edges = [e for e in max(faces, key=lambda f: f.Area).OuterWire.Edges]
    long_edges = [e for e in edges if e.Length > min(15.0, GAP / 2.0) and len(e.Vertexes) == 2 and abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-6]
    for sel, label in ((edges, "all the outer edges"), (long_edges, "the two long edges")):
        for rr in (r, 1.5, 1.0, 0.6):
            try:
                f = s.makeFillet(rr, sel)
                if f.isValid() and len(f.Solids) == 1:
                    print("inner face: %s filleted, r %.1f" % (label, rr))
                    return f
            except Exception:
                pass
    print("inner face fillet failed")
    return s


LOGO_ARCS = ((40.0, 24.0, 8.0, 2.8), (47.0, 17.0, 15.0, 2.0), (54.0, 10.0, 22.0, 1.5))   # the mark's three arcs in the logo's 64-unit box (y down): centre, radius, stroke width; each runs 270 degrees clockwise on screen from the
LOGO_DOT, LOGO_ROT, LOGO_CLIP_X, LOGO_CENTRE = (32.0, 32.0, 3.2), 45.0, 64.0, (46.4, 32.0)   # point left of its centre; the dot; the group is turned 45 degrees clockwise about (32, 32); the page header shows the mark cut off at x = 64 (the box of its nested SVG)


def logo_faces(scale):
    """The CANARY mark (the point and its expanding arcs, as in docs/branding/canary-logo.svg and the page header, cut off at the right as there) as planar faces in the XY plane, y up, in mm (the logo's units x scale),
    centred on the middle of what is shown. The geometry is read from the same numbers as the logo's SVG; no artwork file is copied here."""
    cos_r, sin_r = math.cos(math.radians(LOGO_ROT)), math.sin(math.radians(LOGO_ROT))

    def place(x, y):                                            # SVG coordinates (y down) -> turned about (32, 32) -> mm, y up, centred
        dx, dy = x - 32.0, y - 32.0
        xr, yr = 32.0 + dx * cos_r - dy * sin_r, 32.0 + dx * sin_r + dy * cos_r
        return V((xr - LOGO_CENTRE[0]) * scale, -(yr - LOGO_CENTRE[1]) * scale, 0.0)

    def stroke(cx, cy, r, w):
        half, pts = w / 2.0, []
        a0, a1, step = 180.0, 450.0, 3.0
        n = int(round((a1 - a0) / step))
        ang = [math.radians(a0 + (a1 - a0) * i / n) for i in range(n + 1)]
        pts += [(cx + (r + half) * math.cos(a), cy + (r + half) * math.sin(a)) for a in ang]                                    # the outer edge, start to end
        pe = (cx + r * math.cos(ang[-1]), cy + r * math.sin(ang[-1]))
        pts += [(pe[0] + half * math.cos(ang[-1] + math.radians(k)), pe[1] + half * math.sin(ang[-1] + math.radians(k))) for k in range(10, 180, 10)]   # the round end cap
        pts += [(cx + (r - half) * math.cos(a), cy + (r - half) * math.sin(a)) for a in reversed(ang)]                          # the inner edge, back
        ps = (cx + r * math.cos(ang[0]), cy + r * math.sin(ang[0]))
        pts += [(ps[0] + half * math.cos(ang[0] + math.radians(k)), ps[1] + half * math.sin(ang[0] + math.radians(k))) for k in range(190, 360, 10)]   # the round start cap
        q = [place(x, y) for x, y in pts]
        return Part.Face(Part.makePolygon(q + [q[0]]))

    faces = [stroke(*arc) for arc in LOGO_ARCS]
    c = place(LOGO_DOT[0], LOGO_DOT[1])
    faces.append(Part.Face(Part.Wire(Part.makeCircle(LOGO_DOT[2] * scale, c, V(0, 0, 1)))))
    return faces


def logo_relief(zc):
    """The mark embossed on the strap's outer face (the +X side), as its own solid (it reaches INLAY_DEPTH below the face, so the strap with this cut out of it is the inlay body), centred on Z = zc and Y = 0, standing EMB_H proud of the cylinder of radius R_OUT, upright and reading from outside (the dot towards +Z)."""
    s = EMB_SCALE
    clip = box(-100.0, 100.0, -100.0, 100.0, -100.0, 100.0)
    umax = (LOGO_CLIP_X - LOGO_CENTRE[0]) * s
    parts = []
    for f in logo_faces(s):
        solid = f.extrude(V(0, 0, 14.0))
        solid = solid.common(box(-100.0, umax, -100.0, 100.0, -1.0, 15.0))                      # cut off at the right, as in the page header
        solid.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)                                              # the extrusion (z) -> +X; the picture's x -> -Z
        solid.translate(V(R_OUT - 6.0, 0, zc))
        parts.append(solid)
    mark = parts[0].fuse(parts[1:]) if len(parts) > 1 else parts[0]
    shell = cyl(R_OUT + EMB_H, zc - 40.0, zc + 40.0).cut(cyl(R_OUT - INLAY_DEPTH, zc - 41.0, zc + 41.0))
    return mark.common(shell)


def cable_axis():
    """(x, y) of the cable's centre line: against the tube (0.05 mm off it) at REC_ANGLE from the vertical."""
    r = TUBE_R + CABLE_D / 2.0 + 0.05
    return r * math.sin(math.radians(REC_ANGLE)), r * math.cos(math.radians(REC_ANGLE))


def cable_recess():
    """A smooth round recess for the cable along the middle of the top face, the whole length of the spine (through the threads, open at both ends, each end flared 1 mm for a smooth entry and exit)."""
    x, y = cable_axis()
    z0 = PLAIN_END - THREAD_L - 1.0
    z1 = GAP - z0
    rec = Part.makeCylinder(REC_R, z1 - z0, V(x, y, z0), V(0, 0, 1))
    flare0 = Part.makeCone(REC_R + 1.2, REC_R, 1.2, V(x, y, PLAIN_END - THREAD_L - 0.0), V(0, 0, 1))      # the thread's rear end is at PLAIN_END - THREAD_L
    flare1 = Part.makeCone(REC_R + 1.2, REC_R, 1.2, V(x, y, GAP - (PLAIN_END - THREAD_L)), V(0, 0, -1))
    return rec.fuse([flare0, flare1])


def soften_recess(s, r=0.5):
    """Break the long edges of the cable recess (r mm): where it meets the top face (along the whole spine) and, between the windows, where it meets the strap's inner tip face (a wedge of about 28 degrees: a really sharp edge)."""
    xc, yc = cable_axis()
    edges = []
    for f in s.Faces:
        if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - REC_R) < 1e-3 and abs(f.Surface.Center.x - xc) < 1e-3:
            for e in f.Edges:
                bb = e.BoundBox
                if len(e.Vertexes) == 2 and bb.ZLength > min(20.0, GAP / 2.0) and bb.XLength < 1e-3 and bb.YLength < 1e-3 and (abs(bb.XMin - X_FLAT) < 1e-3 or abs(bb.YMin - Y_HALF) < 1e-3):
                    if not any(e.isSame(q) for q in edges):
                        edges.append(e)
    for rr in (r, 0.4, 0.3):
        for sel in (edges, [e for e in edges if abs(e.BoundBox.XMin - X_FLAT) < 1e-3]):
            try:
                f = s.makeFillet(rr, sel)
                if f.isValid() and len(f.Solids) == 1:
                    print("recess edges: %d long edges filleted, r %.1f" % (len(sel), rr))
                    return f
            except Exception:
                pass
    print("recess edges: the fillet failed (%d edges)" % len(edges))
    return s


def tie_zs():
    """Z of the tie slots: one each side of the embossed mark, clear of it (a spine of 30 mm or less has no mark and one slot at mid-span)."""
    zc = GAP / 2.0
    if GAP > 30.0:
        d = LOGO_LEN / 2.0 + TIE_CLEAR + TIE_Z / 2.0
        return (zc - d, zc + d)
    return (zc,)


def make_spine(pockets=True, mark=True):
    half = spine_half(pockets)
    other = half.copy()
    other.rotate(V(0, 0, GAP / 2.0), V(1, 0, 0), 180.0)
    s = half.fuse(other).removeSplitter()
    top = R_OUT + CROWN_H + 1.0
    for zc in tie_zs():                                                  # tie slots near the top edge, below the recess, after the halves are joined (the slots are on the +Y edge only)
        s = s.cut(box(X_FLAT, top, TIE_Y - TIE_T / 2.0, TIE_Y + TIE_T / 2.0, zc - TIE_Z / 2.0, zc + TIE_Z / 2.0))
    s = soften_recess(s.cut(cable_recess()))                             # the smooth recess for the cable along the middle of the top face, its two long edges broken
    s = soften_inner_face(s)
    if mark and GAP > 30.0:                                              # the mark on the outer face (a spine of 30 mm or less is too short for it)
        s = s.fuse(logo_relief(GAP / 2.0)).removeSplitter()
    return s


def ring_slope():
    return (RING_FRONT - RING_BACK) / (RING_L - RING_BACK_ROUND - RING_FRONT_CHAMFER)


def ring_flat_r():
    """The outside radius over the plain part: the cone's radius FLAT_L mm from the front."""
    return RING_BACK + ring_slope() * (RING_L - FLAT_L - RING_BACK_ROUND)


def ring_outside(z0, z1):
    """The ring's outside as a solid of revolution: a cone, larger at the front (z1) like the thread but plain (a cylinder) over the first FLAT_L mm from the front, with a rounded back edge and a small chamfer at the front."""
    f = RING_BACK_ROUND
    rt = ring_flat_r()
    c45 = math.sin(math.radians(45.0))
    prof = Part.Wire([
        Part.makeLine(V(30.0, 0, z0), V(RING_BACK - f, 0, z0)),
        Part.Arc(V(RING_BACK - f, 0, z0), V(RING_BACK - f + f * c45, 0, z0 + f - f * c45), V(RING_BACK, 0, z0 + f)).toShape(),
        Part.makeLine(V(RING_BACK, 0, z0 + f), V(rt, 0, z1 - FLAT_L)),
        Part.makeLine(V(rt, 0, z1 - FLAT_L), V(rt, 0, z1 - RING_FRONT_CHAMFER)),
        Part.makeLine(V(rt, 0, z1 - RING_FRONT_CHAMFER), V(rt - RING_FRONT_CHAMFER, 0, z1)),
        Part.makeLine(V(rt - RING_FRONT_CHAMFER, 0, z1), V(30.0, 0, z1)),
        Part.makeLine(V(30.0, 0, z1), V(30.0, 0, z0)),
    ])
    return Part.Face(prof).revolve(V(0, 0, 0), V(0, 0, 1), 360.0)


def make_ring():
    z1 = PLAIN_END
    z0 = z1 - RING_L
    rr = -SEAT_INT
    r_crest = T_MINOR + rr
    r_root = T_MAJOR + rr
    ring = ring_outside(z0, z1).cut(cone_z(r_crest + CREST_UP, z0 - 1.0, z1 + 1.0))
    base = r_crest - 0.1
    hw = lambda r: RIDGE_TOP / 2.0 + (T_MAJOR - (r - rr)) + CLR_AX                       # the spine's ridge shape shifted radially by rr: the flanks keep their spacing
    groove = helical([(base, -hw(base)), (base, hw(base)), (r_root, hw(r_root)), (r_root, -hw(r_root))], base, z0 - 1.0, z1 + 1.0, THREAD_PHASE)
    ring = ring.cut(groove)
    # fine grip flutes parallel to the outer cone (the taper itself shows the way the ring goes on: larger end first, towards the flange)
    slope = ring_slope()
    r_start = RING_BACK + slope * (-1.0 - RING_BACK_ROUND)                                  # the cone's radius at z0 - 1
    z_t = z1 - FLAT_L                                                                       # the cone ends here; over the plain part in front of it the flutes run parallel to the axis
    rt = ring_flat_r()
    for i in range(FLUTES):
        a = 2.0 * math.pi * (i + 0.5) / FLUTES
        rc = r_start + FLUTE_R - FLUTE_DEPTH
        d = V(slope * math.cos(a), slope * math.sin(a), 1.0)
        d.normalize()
        ring = ring.cut(Part.makeCylinder(FLUTE_R, (z_t - (z0 - 1.0)) / d.z, V(rc * math.cos(a), rc * math.sin(a), z0 - 1.0), d))
        rf = rt + FLUTE_R - FLUTE_DEPTH
        ring = ring.cut(Part.makeCylinder(FLUTE_R, z1 + 1.0 - (z_t - 0.3), V(rf * math.cos(a), rf * math.sin(a), z_t - 0.3), V(0, 0, 1)))
    return ring


def housing_envelope(z_gap_side):
    """The flange, window and tube as solids (no clearance), the left housing; the right one is its mirror."""
    s = cyl(WIN_R, LUG_FRONT, 0.0)
    s = s.fuse(cyl(COLLAR_R, COLLAR_REAR, LUG_FRONT))
    lug = lug_outline().extrude(V(0, 0, LUG_FRONT - LUG_REAR))
    lug.translate(V(0, 0, LUG_REAR))
    for k in (0, 1):                                                       # the vendor CAD's lug outline, both lugs
        piece = lug.copy()
        if k:
            piece.rotate(V(0, 0, 0), V(0, 0, 1), 180.0)
        s = s.fuse(piece)
    s = s.fuse(cyl(TUBE_R, COLLAR_REAR - 60.0, COLLAR_REAR))
    for a in screw_angles():
        s = s.fuse(cyl_at(HEAD_R, SCREW_RC * math.cos(a), SCREW_RC * math.sin(a), 0.0, HEAD_H))
    return s


def print_spine(shape, offset=None):
    """On its side (the strap's flat Y edge on the bed, +Y up): the least overhang of the six orientations (420 mm2; standing on an end, 743; flat on the outer face, 4300).
    Returns (the placed shape, the offset it was translated by): pass that offset back to place the other parts of the same spine exactly alike."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), 90.0)
    if offset is None:
        b = s.optimalBoundingBox(True, False)
        offset = V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin)
    s.translate(offset)
    return s, offset


def print_ring(shape):
    """Axis up, the wider front face (the end that goes on first towards the flange) on the bed: the outside tapers in as it grows, so nothing overhangs."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(0, 1, 0), 180.0)
    b = s.optimalBoundingBox(True, False)
    s.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    return s


def vol(a, b):
    return a.common(b).Volume


def main():
    spine = make_spine()                                                  # with the mark, for the fit checks
    plain = make_spine(mark=False)                                        # the same without the mark: print this for an unbranded spine
    mark = logo_relief(GAP / 2.0) if GAP > 30.0 else None                 # the mark as its own solid ...
    inlay = plain.cut(mark) if mark is not None else None                 # ... and the strap with its pocket: print both for a branded spine (the mark in the same or another colour)
    ring = make_ring()
    left = housing_envelope(0)
    right = left.copy()
    right.rotate(V(0, 0, GAP / 2.0), V(1, 0, 0), 180.0)
    spine2 = spine.copy()
    spine2.rotate(V(0, 0, GAP / 2.0), V(0, 1, 0), 180.0)                  # the spine at -X: the same part turned end for end about the vertical (its slots, recess and mark stay on top and upright)
    ring_l = ring.copy()
    ring_r = ring.copy()
    ring_r.rotate(V(0, 0, GAP / 2.0), V(1, 0, 0), 180.0)
    bb = spine.BoundBox
    print("spine: valid %s, solids %d, volume %.0f mm3 (%.1f g at 1.3 g/cm3), Z %.1f to %.1f, X %.1f to %.1f, Y %.1f to %.1f" % (spine.isValid(), len(spine.Solids), spine.Volume, spine.Volume * 1.3e-3, bb.ZMin, bb.ZMax, bb.XMin, bb.XMax, bb.YMin, bb.YMax))
    bb = ring.BoundBox
    print("ring: valid %s, solids %d, volume %.0f mm3 (%.1f g), Z %.1f to %.1f, radius %.1f" % (ring.isValid(), len(ring.Solids), ring.Volume, ring.Volume * 1.3e-3, bb.ZMin, bb.ZMax, bb.XMax))
    print("spine vs housings (flange, window, tube; must be 0): %.3f / %.3f mm3; spine vs spine: %.3f; ring vs ring: %.3f" % (
        vol(spine, left) + vol(spine, right), vol(spine2, left) + vol(spine2, right), vol(spine, spine2), vol(ring_l, ring_r)))
    bare = make_spine(False)
    print("window screw heads (assumed %.1f dia x %.1f high): the spine without the relief pockets overlaps them by %.1f mm3, with the pockets by %.3f mm3 (closest %.2f mm)" % (
        2 * HEAD_R, HEAD_H, vol(bare, left) + vol(bare, right), vol(spine, left) + vol(spine, right), min(spine.distToShape(left)[0], spine.distToShape(right)[0])))
    print("ring on the spines: by design the ring's cone is %.2f mm tighter than the spines' at its stop (radial interference at the seat; the cones have %.1f degrees of half angle, so the ring is free for the first %.1f mm of its %.0f mm of travel and interferes over the last %.1f mm); ring vs the left housing %.3f mm3. "
          "(Not measured as a volume: a boolean between the two nearly parallel cones is unreliable.)" % (SEAT_INT, TAPER_DEG, RING_L - SEAT_INT / TAPER, RING_L, SEAT_INT / TAPER, vol(ring_l, left)))
    bear = lug_outline().cut(Part.Face(Part.Wire(Part.makeCircle(COLLAR_R + FIT_R)))).Area
    print("lug's rear face bearing on the wall behind it: %.0f mm2 per spine (the lug's outline outside the collar); clear width between the spines %.0f mm (strap's inner arc) to %.0f mm (its tips); "
          "wall round the lug slot %.2f mm; tie slots %d per spine (top edge only)" % (bear, 2 * R_IN, 2 * X_FLAT, R_OUT - (LUG_R + FIT_LUG_R), len(tie_zs())))
    # the cable: against the tube inside the lock ring (the ring's bore narrows to its crests' radius at the ring's rear end, 0.78 mm less than at its front), in the recess along the middle of the top face, at REC_ANGLE
    r_crest_rear = T_MINOR - SEAT_INT + CREST_UP - TAPER * RING_L
    xc, yc = cable_axis()
    z_a, z_b = PLAIN_END - THREAD_L - 30.0, GAP - (PLAIN_END - THREAD_L) + 30.0
    cable = Part.makeCylinder(CABLE_D / 2.0, z_b - z_a, V(xc, yc, z_a), V(0, 0, 1))
    rc = math.hypot(xc, yc)
    print("cable (assumed %.1f mm) in the recess: centre (X %.2f, Y %.2f), %.1f degrees from the vertical, radius %.2f; overlap with the spine %.3f, the rings %.3f, the housings (flange, window, tube) %.3f mm3; "
          "%.2f mm to the ring's bore at its rear crests (radius %.2f); recess radius %.2f, the whole spine length, its middle %.1f mm from the face's middle (X %.1f); tie slots at Z %s, Y %.1f: %.2f mm of strap between a slot and the recess's floor" % (
              CABLE_D, xc, yc, math.degrees(math.atan2(xc, yc)), rc, vol(cable, spine), vol(cable, ring_l) + vol(cable, ring_r), vol(cable, left) + vol(cable, right),
              r_crest_rear - rc - CABLE_D / 2.0, r_crest_rear, REC_R, abs(xc - 23.05), 23.05, ", ".join("%.1f" % z for z in tie_zs()), TIE_Y, (yc - REC_R) - (TIE_Y + TIE_T / 2.0)))
    relief = logo_relief(GAP / 2.0) if GAP > 30.0 else None
    rb = relief.BoundBox if relief is not None else None
    if relief is not None:
        slots = [box(X_FLAT, R_OUT + 1.0, TIE_Y - TIE_T / 2.0, TIE_Y + TIE_T / 2.0, zc - TIE_Z / 2.0, zc + TIE_Z / 2.0) for zc in tie_zs()]
        print("mark on the outer face: %d solids, %.0f mm3, standing %.1f proud (0 = flush); Y %.1f to %.1f, Z %.1f to %.1f (the face is Y +-%.1f, Z %.1f to %.1f); nearest tie slot %.2f mm from it" % (
            len(relief.Solids), relief.Volume, EMB_H, rb.YMin, rb.YMax, rb.ZMin, rb.ZMax, Y_HALF, PLAIN_END, GAP - PLAIN_END, min(relief.distToShape(sl)[0] for sl in slots)))
    print("ring: outside radius %.2f at the back, %.2f over the front %.0f mm (the plain part), %.2f at the front face" % (RING_BACK, ring_flat_r(), FLAT_L, ring_flat_r() - RING_FRONT_CHAMFER))
    if mark is not None:
        print("branding parts: plain body %.0f mm3 (%d solids, valid %s); inlay body %.0f mm3 (%d solids, valid %s), pocket %.1f mm3 deep %.1f; mark %.0f mm3 (%d solids, valid %s); inlay + mark - branded spine = %.3f mm3 (must be 0); "
              "mark overlap with the inlay body %.3f mm3 (must be 0)" % (plain.Volume, len(plain.Solids), plain.isValid(), inlay.Volume, len(inlay.Solids), inlay.isValid(), plain.Volume - inlay.Volume, INLAY_DEPTH,
              mark.Volume, len(mark.Solids), mark.isValid(), abs(inlay.Volume + mark.Volume - spine.Volume), vol(inlay, mark)))
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("housing_spacer")
    for name, sh in (("spine", spine), ("spine_2", spine2), ("ring_left", ring_l), ("ring_right", ring_r), ("housing_left", left), ("housing_right", right)):
        o = doc.addObject("Part::Feature", name)
        o.Shape = sh
    for name, sh in (("spine_plain", plain), ("spine_inlay", inlay), ("spine_mark", mark)):               # the branding parts, for colouring and checking (the spines above carry the mark fused on)
        if sh is not None:
            doc.addObject("Part::Feature", name).Shape = sh
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "housing_spacer%s.FCStd" % SUFFIX))
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    spine_files = [("housing_spine" + SUFFIX, plain)]                                      # the plain body: no mark, no pocket
    if mark is not None:
        spine_files += [("housing_spine_inlay", inlay), ("housing_spine_mark", mark)]
    _, ref = print_spine(spine)                                                            # one placement for all of them (from the branded spine's box), so that they register when loaded together
    for name, sh in spine_files + ([] if SUFFIX else [("lock_ring", ring)]):                # the ring is the same for every length
        pr = print_ring(ring) if name == "lock_ring" else print_spine(sh, ref)[0]
        for fn, shape in ((os.path.join(OUT_STL, name + ".stl"), sh), (os.path.join(OUT_STL, "print", name + "_print.stl"), pr)):
            m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.3, Relative=False)       # fine: the conical threads leave gaps at the default tolerance
            m.write(fn)

main()
