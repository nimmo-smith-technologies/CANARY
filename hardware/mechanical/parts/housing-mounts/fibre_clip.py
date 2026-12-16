# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Fibre clips for the laser cage (issue #21): two curved U-channel caps that press into the cage's fibre groove (laser_cage.py, "channel") over the coiled fibre, one for the groove on the top part
and one for the groove in the fins under the board. Each follows the whole arc of its groove and has snap posts that reach inwards (towards the axis) past the frame's inner surface and grip it, so that the
fibre stays in the groove while the frame is handled, before it goes into the tube.

Built in the cage's own frame (X the optical axis, angles from +Y towards +Z, as laser_cage.py). The groove there has a floor at radius 23.2, a vertical front wall at X -25.8 and a rear wall that falls back
1.1 : 1 from the floor (X -37.7 at the floor); the cage's outer radius is 24.5 and the tube's bore 25.0; the fibre is 0.9 mm (seven turns, X -35.75 to -29.45, its top at radius 24.1). Where the floor exists at X -32
(sampled on the real cage): the top part from 49.2 to 130.8 degrees, and the two fins from 243.6 to 264.9 and from 275.1 to 296.4 degrees (the fins stand 4.1 mm apart, Y +-2.05; their inner face is the plane Z -20.5).

Cap (both clips): an arch over the fibre, radius 24.2 to 24.8 (web: 0.3 mm proud of the cage, 0.2 mm under the bore), two 0.8 mm legs (radius 23.9 to 24.8) whose outer faces are 12.67 mm apart, the groove's width at
radius 23.9, so that the cap wedges on the sloping rear wall; the fibre lies between the legs, clear of both. The cap follows the groove's whole arc and runs on 2.1 degrees past each end, to the outer face of the hooks.
Hooks: at each end of the arc, 0.8 mm posts stand just outside the end of the frame (0.1 mm clear), joined to the cap's end, and reach inwards past the frame's inner surface with a 0.7 mm lip that
turns under (top) or over (bottom) it, so that the frame's wall is held between the cap and the lips. They stand in the margins either side of the fibre's turns (X -35.75 to -29.45), which run on past the groove's ends.
  top clip     (49.2 to 130.8 degrees) two hooks at each end (four in all): one 2.3 mm wide at the front edge (X -28.1 to -25.8) and one 1.75 mm wide at the rear edge, inside the groove's rear wall (X -37.6 to -35.85); the lips (0.9 mm long) turn
               under the top part's inner surface (radius 21.0) with the lower corner chamfered to lead in.
  bottom clip  (the fins, 242.3 to 297.7 degrees where their material ends, across the 4.1 mm gap) two hooks at each end: one at the front edge (X -28.1 to -25.8) and one at the rear edge (X -37.6 to -36.3); each
               post stands outside the tip of the fin's groove and a flat lip 0.7 mm thick runs back over the fin's inner plane (Z -20.5), 0.05 mm above it, for 1.0 mm.
Print with the front end (X highest) on the bed, the rear leg's end uppermost (X down): every layer is the clip's section, the posts and lips are plain extrusions along X, nothing is an overhang (the front leg's 0.3 mm step excepted); the webs are
0.6 mm, two perimeters, no infill. The board's pins (up to 1.75 mm under it, clipped, down to Z -20.05) can stand over the fins: the bottom lips (Z -20.45 to -19.75, Y about 10 to 11.4) are in that zone, so check on the first fit that none is there.

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD fibre_clip.py
Writes fibre_clip.FCStd and the STLs fibre_clip_top.stl and fibre_clip_bottom.stl into ../../exports/stl/housing-mounts/ (print copies in print/), and prints the fit against the real cage, the coil and the tube. Dimensions in mm.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MNT_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))

# the cage's fibre groove (laser_cage.py: CH_FF, CH_B, FL_R0, R) and the tube
R_CAGE, R_BORE = 24.5, 25.0
FL_R0 = 23.2
GROOVE_FRONT_X = -25.8                      # the vertical front wall (CH_FF + 0.2)
GROOVE_REAR_X0 = -37.7                      # the rear wall at the floor (CH_B - 0.2); it falls back 1.1 mm per mm of radius
SLOPE = 1.1
FIBRE_D, COIL_R, COIL_TURNS, COIL_X0 = 0.9, 23.7, 7, -35.3      # the coil as laser_cage.py make_coil (turns at X -35.3 + i * 0.9)

# the caps
SEAT_R = 23.9                               # the legs' lower ends
WEB_IN, WEB_OUT = 24.2, 24.8
LEG_T = 0.8
PRESS = 0.0                                 # extra width: + wedges higher up the rear wall (stiffer), - sits lower and looser
TOP_ARC = (49.2, 130.8)                     # where the groove floor exists (sampled on the cage at X -32)

# the hooks
R_IN = 21.0                                 # the top part's inner surface
POST_T, POST_C, LIP_R, LIP_REACH = 0.8, 0.1, 0.7, 0.9
EXT = math.degrees((POST_C + POST_T) / 24.5)            # the cap runs on this far (degrees) past the frame's end, to the hooks' outer face
TOP_HOOK_XS = [(-28.1, -25.8), (-37.6, -35.85)]
BOTTOM_HOOK_XS = [(-28.1, -25.8), (-37.6, -36.3)]
BOTTOM_MAT = (242.3, 297.7)                 # where the fins' material ends at the groove (the floor meets the inner plane at 243.6 / 296.4; a sliver of wedge runs on to here)
PLANE_Z = -20.5                             # the fins' inner plane
PLANE_GAP, BOT_LIP_T, BOT_LIP_REACH = 0.05, 0.7, 1.0


def rear_wall_x(r):
    return GROOVE_REAR_X0 - SLOPE * (r - FL_R0)


def make_cap(a0, a1):
    xf = GROOVE_FRONT_X                                 # front leg's outer face against the vertical wall
    xr = rear_wall_x(SEAT_R) - PRESS                    # rear leg's outer face (parallel, vertical in the section) meets the wall at the seat
    pts = [(xr, SEAT_R), (xr + LEG_T, SEAT_R), (xr + LEG_T, WEB_IN), (xf - LEG_T, WEB_IN), (xf - LEG_T, SEAT_R), (xf, SEAT_R), (xf, WEB_OUT), (xr, WEB_OUT), (xr, SEAT_R)]
    w = Part.makePolygon([V(x, r, 0) for x, r in pts])
    cap = Part.Face(w).revolve(V(0, 0, 0), V(1, 0, 0), a1 - a0)
    cap.rotate(V(0, 0, 0), V(1, 0, 0), a0)
    return cap


def prism_yz(pts, x0, x1):
    """A prism over the polygon pts [(Y, Z)] from X x0 to x1."""
    w = Part.makePolygon([V(x0, y, z) for y, z in pts] + [V(x0, pts[0][0], pts[0][1])])
    return Part.Face(w).extrude(V(x1 - x0, 0, 0))


def make_hook(theta, end, x0, x1):
    """A hook at the end of the top arc at angle theta (end = +1 at its far end, -1 at its near end; the interior is towards the arc's middle). Section in (radius, t) with t along the arc's tangent,
    outward from the end face positive; mapped onto (Y, Z) at the angle theta."""
    c, T = POST_C, POST_T
    ch = 0.35
    rp = [(WEB_OUT - 0.2, c), (WEB_OUT - 0.2, c + T), (R_IN - LIP_R, c + T), (R_IN - LIP_R, -LIP_REACH + ch), (R_IN - LIP_R + ch, -LIP_REACH), (R_IN - 0.05, -LIP_REACH), (R_IN - 0.05, c)]
    u = (math.cos(math.radians(theta)), math.sin(math.radians(theta)))
    wv = (-math.sin(math.radians(theta)), math.cos(math.radians(theta)))
    pts = [(r * u[0] + end * t * wv[0], r * u[1] + end * t * wv[1]) for r, t in rp]
    return prism_yz(pts, x0, x1)


def make_top():
    a0, a1 = TOP_ARC
    out = make_cap(a0 - EXT, a1 + EXT)
    for x0, x1 in TOP_HOOK_XS:
        out = out.fuse(make_hook(a1, +1, x0, x1)).fuse(make_hook(a0, -1, x0, x1))
    return out.removeSplitter()


def make_bottom_hook(x0, x1):
    """The hook at the end at angle BOTTOM_MAT[1] (Y > 0): a radial post just outside the end of the fin's groove, joined to the cap's end, and a flat lip back over the fin's inner plane."""
    th = BOTTOM_MAT[1]
    c, T = POST_C, POST_T
    u = (math.cos(math.radians(th)), math.sin(math.radians(th)))
    wv = (-math.sin(math.radians(th)), math.cos(math.radians(th)))
    zt = PLANE_Z + PLANE_GAP + BOT_LIP_T                                # the lip's top
    r_l = (zt - c * wv[1]) / u[1]                                       # the post's inner end, where its inner edge reaches the lip's top
    P = lambda r, t: (r * u[0] + t * wv[0], r * u[1] + t * wv[1])
    post = prism_yz([P(WEB_OUT - 0.2, c), P(WEB_OUT - 0.2, c + T), P(r_l, c + T), P(r_l, c)], x0, x1)
    y_tip = math.sqrt(FL_R0 ** 2 - PLANE_Z ** 2)                         # where the groove floor meets the plane: the tip of the fin's material
    y_far = P(r_l, c + T)[0]
    z0 = PLANE_Z + PLANE_GAP
    lip = prism_yz([(y_tip - BOT_LIP_REACH, z0), (y_far, z0), (y_far, zt), (y_tip - BOT_LIP_REACH, zt)], x0, x1)
    return post.fuse(lip)


def make_bottom():
    a0, a1 = BOTTOM_MAT
    out = make_cap(a0 - EXT, a1 + EXT)
    for x0, x1 in BOTTOM_HOOK_XS:
        h = make_bottom_hook(x0, x1)
        out = out.fuse(h).fuse(h.mirror(V(0, 0, 0), V(0, 1, 0)))
    return out.removeSplitter()


def make_coil():
    out = None
    for i in range(COIL_TURNS):
        t = Part.makeTorus(COIL_R, FIBRE_D / 2.0, V(COIL_X0 + i * FIBRE_D, 0, 0), V(1, 0, 0))
        out = t if out is None else out.fuse(t)
    return out


def load_cage():
    path = os.path.join(HERE, "laser_cage.py")
    os.environ["CAGE_DIR"] = HERE
    src = open(path).read().rsplit("\nmain()", 1)[0] + "\n"
    g = {"__name__": "lc"}
    exec(compile(src, "laser_cage.py", "exec"), g)
    return g


def print_copy(sh):
    """X down: the clip's front end (X highest) on the bed, turned over from the first orientation."""
    c = sh.copy()
    c.rotate(V(0, 0, 0), V(0, 1, 0), 90.0)               # X -> -Z
    bb = c.BoundBox
    c.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
    return c


def report(name, clip, cage, board, coil):
    bb = clip.BoundBox
    print("%s: volume %.1f mm3, X %.2f to %.2f, Y %.1f to %.1f, Z %.1f to %.1f; max radius %.2f" % (name, clip.Volume, bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax,
          max(math.hypot(v.Point.y, v.Point.z) for v in clip.Vertexes)))
    print("  vs the cage: overlap %.4f mm3, closest %.3f mm; vs the board: overlap %.4f mm3, closest %.3f mm; vs the coil: overlap %.4f mm3, closest %.3f mm" % (
        clip.common(cage).Volume, clip.distToShape(cage)[0], clip.common(board).Volume, clip.distToShape(board)[0], clip.common(coil).Volume, clip.distToShape(coil)[0]))


def main():
    top, bottom = make_top(), make_bottom()
    assert top.isValid() and bottom.isValid() and top.Volume > 0 and bottom.Volume > 0
    g = load_cage()
    cage, board, coil = g["make_cage"](), g["make_board"](), make_coil()
    others = {n: g["make_" + n]() for n in ("module", "connector", "pack")}
    print("top arc %.1f to %.1f (%.1f degrees, %.1f mm long at radius %.1f); bottom arc %.1f to %.1f (%.1f degrees, %.1f mm)" % (
        TOP_ARC[0], TOP_ARC[1], TOP_ARC[1] - TOP_ARC[0], math.radians(TOP_ARC[1] - TOP_ARC[0]) * WEB_IN, WEB_IN, BOTTOM_MAT[0], BOTTOM_MAT[1], BOTTOM_MAT[1] - BOTTOM_MAT[0],
        math.radians(BOTTOM_MAT[1] - BOTTOM_MAT[0]) * WEB_IN))
    report("top clip", top, cage, board, coil)
    report("bottom clip", bottom, cage, board, coil)
    for n, sh in others.items():
        print("vs the %s: top overlap %.4f mm3 (closest %.2f mm), bottom overlap %.4f mm3 (closest %.2f mm)" % (n, top.common(sh).Volume, top.distToShape(sh)[0], bottom.common(sh).Volume, bottom.distToShape(sh)[0]))
    print("the web is 0.2 mm under the tube bore (%.1f) and %.2f mm over the cage's surface; outer width %.2f mm (the groove: %.2f at radius %.1f)" % (
        R_BORE, WEB_OUT - R_CAGE, GROOVE_FRONT_X - rear_wall_x(SEAT_R) + PRESS, GROOVE_FRONT_X - rear_wall_x(SEAT_R), SEAT_R))
    os.makedirs(OUT_STL, exist_ok=True)
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    doc = FreeCAD.newDocument("fibre_clip")
    for name, sh in (("top", top), ("bottom", bottom)):
        obj = doc.addObject("Part::Feature", "fibre_clip_" + name)
        obj.Shape = sh
        Mesh.export([obj], os.path.join(OUT_STL, "fibre_clip_%s.stl" % name))
        p = print_copy(sh)
        po = doc.addObject("Part::Feature", "fibre_clip_%s_print" % name)
        po.Shape = p
        path = os.path.join(print_dir, "fibre_clip_%s_print.stl" % name)
        Mesh.export([po], path)
        m = Mesh.Mesh(path)
        print("print copy %s: %.1f x %.1f x %.1f mm (front end on the bed, X down); mesh solid=%s non-manifold=%s facets=%d" % (
            name, p.BoundBox.XLength, p.BoundBox.YLength, p.BoundBox.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "fibre_clip.FCStd"))


main()
