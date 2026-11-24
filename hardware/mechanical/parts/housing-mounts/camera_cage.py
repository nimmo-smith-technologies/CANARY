# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Camera cage for the window flange (BR-102922-998, issue #21): one printed piece that holds the camera board (Arducam B0332, outer frame cut off) behind the window,
inserted turned 45 degrees and turned 45 degrees clockwise (seen from the tube side) into place, where M3 screws from the back lock it to the flange's lugs.

  ring   z -3 to 0, behind the lugs, with the four M3 clearance holes that line up with the lugs' holes after the turn.
  tube   z 0 to 6, outside diameter 37: it runs inside the lugs (their inner radius is 19.0 mm) so the unit can turn without grooves.
  posts  z 6 to 12.5, above the lugs' taper: four cones, each with its outer side straight at r 22.3 (0.7 mm from the bore wall) and widening sideways (and outward, on a chamfer) to the tube, and never over the tube's bore; a 45 degree chamfer under each, from the tube wall, carries the overhang. The posts have ø2.1 pilot holes for the board's 2.5 mm tapping screws.
         The post beside the USB wires (the lower-left hole in the datasheet's sensor-side view) widens away from the wires,
         and the tube has a notch below the USB connector and its plug.

Axes are the flange's own: Z is the optical axis, 0 at the flange's inner (tube side) face, 21.5 at its window face; the lugs' M3 holes are at (+-15.2, +-15.2).
The cage is drawn in its final position; inserted it is turned by -45 degrees about Z (clockwise from the tube side is positive about +Z).
Board (2 mm, z 12.5 to 14.5), sensor surface at z 15.0 (0.5 mm proud), the 4 mm retaining piece on its front (z 14.5 to 18.5, 3 mm from the window), and the
domed screw heads (1.75 mm high) are modelled too, for the clearance checks and the 3D view.

Checks printed: overlap and closest distance of every part to the flange CAD in the final position, and swept through the turn (in 5 degree steps) and
along the insertion path.

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD camera_cage.py
Writes camera_cage.FCStd (the parts) and camera_cage_view.FCStd (parts with a copy of the flange, for looking at in 3D; the flange is vendor geometry, not ours),
and the STLs into ../../exports/stl/housing-mounts/ (print copies in print/: the cage with the ring on the bed, and a dummy board with its retaining piece for fit tests).
Dimensions in mm, from the vendor CAD of the flange (confirmed by Alex against the manufactured parts) and the Arducam datasheet.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MNT_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))
FLANGE_FILE = os.path.normpath(os.path.join(HERE, "..", "..", "vendor", "blue-robotics", "BR-102922-998_Rev_5.FCStd"))

# ---- the flange (vendor CAD) ------------------------------------------------------------------------------------------------
LUG_HOLE = 15.2                  # the M3 holes at (+-LUG_HOLE, +-LUG_HOLE)
LUG_INNER_R = 19.0               # inner radius of the lugs for the first 2.4 mm, then they taper into the bore by z 5.8
LUG_TOP_Z = 6.0
BORE_R = 23.0

# ---- the cage -------------------------------------------------------------------------------------------------------------
RING_R, RING_T = 23.8, 3.0
TUBE_R_OUT, TUBE_R_IN = 18.5, 15.5               # outside ø37; the opening ø31 lets the wires through
TUBE_TOP = LUG_TOP_Z
M3_CLEAR = 3.6
POST_AXIS_R = 19.8                               # the board's 28 mm holes, at (+-14, +-14) in its upright orientation
POST_TOP_R, POST_OUT_R = 2.5, 22.3               # top radius; outer edge at the top, 0.7 mm from the bore wall
POST_BASE_OUT = 20.8                             # the base's outer edge: the post leans out 1.5 mm over its height, so that the 45 degree chamfer under the overhang clears the lugs
                                                 # (a flatter one would touch the taper); its inner edge is the tube's bore, so nothing overhangs the opening
POST_BASE_RAD = (POST_BASE_OUT - TUBE_R_IN) / 2.0   # half the base's radial length (2.65 mm)
POST_BASE_TAN = 4.0                              # half the base's width along the ring (the connector post's is smaller)
BOARD_BACK, BOARD_T = 12.5, 2.0
PILOT_D, PILOT_DEPTH = 2.1, 6.0                 # the posts are 6.5 mm tall above the tube; a deeper hole would break through the chamfer under them

# ---- the camera board and the retaining piece ---------------------------------------------------------------------------------
BOARD_SIDE, BOARD_DIAG = 33.3, 43.0
BOARD_HOLE_SQUARE, BOARD_HOLE_D = 28.0, 2.8
RET_L, RET_W, RET_T, RET_WINDOW_D = 22.0, 10.0, 4.0, 9.0
LENS_HOLDER_PITCH, LENS_HOLDER_PILOT = 18.0, 1.5
DOME_R_BASE, DOME_H = 2.45, 1.75                 # the screw heads (domed, 1.75 mm above the PCB)
CONNECTOR_POST = (-14.0, -14.0)                  # beside the USB block in the datasheet's sensor-side view
# the USB connector (datasheet: 7.56 x 3.81 mm block at x -10.8 to -3.2, y -15.1 to -11.3 in the board's own frame, which is the cage's frame in its final position) and its plug
# foul the tube, so the tube is cut away there: a notch down from the top of the tube. The depth is a guess for the plug's height: to check against the real plug.
USB_NOTCH_X, USB_NOTCH_Y, USB_NOTCH_DEPTH = (-11.0, -2.0), (-17.0, -10.0), 5.0


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_z(z0, z1, x, y, r):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def clean(shape):
    """The shape with its coplanar faces merged, unless that leaves it invalid (a merge can; then the plain fusion is kept)."""
    merged = shape.copy().removeSplitter()                 # removeSplitter works on the shape it is called on, so a copy keeps the original if the merge fails
    return merged if merged.isValid() else shape


def corner_radius():
    return (BOARD_SIDE * math.sqrt(2.0) - BOARD_DIAG) / (2.0 * (math.sqrt(2.0) - 1.0))


def ellipse_wire(rad, tan, u, v, z):
    """Ellipse with semi-axes rad (along the radius, u) and tan (sideways, v), centred at (u, v, z), as a wire whose start point is on the sideways axis."""
    e = Part.Ellipse(V(u, v + tan, z), V(u + rad, v, z), V(u, v, z))
    return Part.Wire([e.toShape()])


def post(hx, hy, base_rad, base_tan, base_u, base_v):
    """One post at the hole (hx, hy): a cone from the base ellipse at z = TUBE_TOP (semi-axes base_rad along the radius and base_tan sideways, centre base_u along the radius and
    base_v sideways) up to the top circle (radius POST_TOP_R at the hole) at BOARD_BACK, with the chamfer below the base and the pilot hole in the top. All in the post's own
    frame (u outward), then turned into place. The base stays on the tube's wall inwards (its inner edge is the bore), and overhangs it outwards, on the chamfer."""
    ang = math.degrees(math.atan2(hy, hx))
    c = Part.makeCircle(POST_TOP_R, V(POST_AXIS_R, 0, BOARD_BACK), V(0, 0, 1))
    c.rotate(V(POST_AXIS_R, 0, BOARD_BACK), V(0, 0, 1), 90.0)            # its start point on the sideways axis too, so the loft does not twist
    top = Part.Wire([c])
    base = ellipse_wire(base_rad, base_tan, base_u, base_v, TUBE_TOP)
    body = Part.makeLoft([base, top], True, True)
    # the support under the overhang: a 45 degree chamfer from the tube's outer face up to the base's outer edge, cut to the base's footprint
    base_out, base_in = base_u + base_rad, base_u - base_rad
    zb = TUBE_TOP - max(0.0, base_out - TUBE_R_OUT)         # where the chamfer leaves the tube's outer face
    pts = [(base_in, TUBE_TOP)]
    if base_in < TUBE_R_IN:
        pts.append((TUBE_R_IN, TUBE_TOP - (TUBE_R_IN - base_in)))
    pts += [(TUBE_R_OUT, zb), (base_out, TUBE_TOP)]
    poly = [V(u, 0, z) for u, z in pts]
    poly.append(poly[0])
    prism = Part.Face(Part.makePolygon(poly)).extrude(V(0, 2 * (base_tan + 1.0), 0))
    prism.translate(V(0, -(base_tan + 1.0) + base_v, 0))
    footprint = Part.Face(ellipse_wire(base_rad, base_tan, base_u, base_v, zb - 2.0)).extrude(V(0, 0, TUBE_TOP + 0.2 - (zb - 2.0)))
    chamfer = prism.common(footprint)
    s = clean(body.fuse(chamfer))
    s = s.cut(cyl_z(BOARD_BACK - PILOT_DEPTH, BOARD_BACK + 0.1, POST_AXIS_R, 0, PILOT_D / 2.0))
    s.rotate(V(0, 0, 0), V(0, 0, 1), ang)
    return s


def make_cage():
    s = cyl_z(-RING_T, 0.0, 0, 0, RING_R).cut(cyl_z(-RING_T - 0.1, 0.1, 0, 0, TUBE_R_IN))
    for sx in (1, -1):
        for sy in (1, -1):
            s = s.cut(cyl_z(-RING_T - 0.1, 0.1, sx * LUG_HOLE, sy * LUG_HOLE, M3_CLEAR / 2.0))
    s = s.fuse(cyl_z(-0.2, TUBE_TOP + 0.2, 0, 0, TUBE_R_OUT).cut(cyl_z(-0.3, TUBE_TOP + 0.3, 0, 0, TUBE_R_IN)))
    h = BOARD_HOLE_SQUARE / 2.0
    for sx in (1, -1):
        for sy in (1, -1):
            if (sx * h, sy * h) == CONNECTOR_POST:
                # the connector post: smaller, and its base moved sideways away from the wires (which lie towards +x of this hole)
                p = post(sx * h, sy * h, POST_BASE_RAD, 3.2, POST_BASE_OUT - POST_BASE_RAD, -1.3)
            else:
                p = post(sx * h, sy * h, POST_BASE_RAD, POST_BASE_TAN, POST_BASE_OUT - POST_BASE_RAD, 0.0)
            s = s.fuse(p)
    # the notch for the USB connector and its plug, through the tube wall from the top of the tube
    notch = box(USB_NOTCH_X[0], USB_NOTCH_X[1], USB_NOTCH_Y[0], USB_NOTCH_Y[1], TUBE_TOP - USB_NOTCH_DEPTH, TUBE_TOP + 0.3)   # to the top of the tube (which stands 0.2 mm above TUBE_TOP)
    s = s.cut(notch)
    return clean(s)


def make_board():
    r = corner_radius()
    plate = box(-BOARD_SIDE / 2, BOARD_SIDE / 2, -BOARD_SIDE / 2, BOARD_SIDE / 2, BOARD_BACK, BOARD_BACK + BOARD_T)
    plate = plate.makeFillet(r, [e for e in plate.Edges if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-6
                                 and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-6])
    h = BOARD_HOLE_SQUARE / 2.0
    for sx in (1, -1):
        for sy in (1, -1):
            plate = plate.cut(cyl_z(BOARD_BACK - 0.1, BOARD_BACK + BOARD_T + 0.1, sx * h, sy * h, BOARD_HOLE_D / 2.0))
    front = BOARD_BACK + BOARD_T
    ret = box(-RET_L / 2, RET_L / 2, -RET_W / 2, RET_W / 2, front, front + RET_T)
    ret = ret.cut(cyl_z(front - 0.1, front + RET_T + 0.1, 0, 0, RET_WINDOW_D / 2.0))
    for sx in (1, -1):
        ret = ret.cut(cyl_z(front - 0.1, front + RET_T + 0.1, sx * LENS_HOLDER_PITCH / 2.0, 0, LENS_HOLDER_PILOT / 2.0))
    return clean(plate.fuse(ret))


def make_domes():
    h = BOARD_HOLE_SQUARE / 2.0
    front = BOARD_BACK + BOARD_T
    rs = (DOME_R_BASE ** 2 + DOME_H ** 2) / (2.0 * DOME_H)
    out = None
    for sx in (1, -1):
        for sy in (1, -1):
            sphere = Part.makeSphere(rs, V(sx * h, sy * h, front + DOME_H - rs))
            d = sphere.common(cyl_z(front, front + DOME_H + 0.1, sx * h, sy * h, DOME_R_BASE))
            out = d if out is None else out.fuse(d)
    return out


def load_flange():
    doc = FreeCAD.openDocument(FLANGE_FILE)
    shape = [o for o in doc.Objects if o.TypeId == "Part::Feature"][0].Shape.copy()
    FreeCAD.closeDocument(doc.Name)
    return shape


def turned(shape, deg, dz=0.0):
    s = shape.copy()
    if deg:
        s.rotate(V(0, 0, 0), V(0, 0, 1), deg)
    if dz:
        s.translate(V(0, 0, dz))
    return s


def main():
    parts = {"cage": make_cage(), "board": make_board(), "screw_heads": make_domes()}
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-12s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f  z %.1f to %.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength, bb.ZMin, bb.ZMax))
    os.makedirs(OUT_STL, exist_ok=True)
    doc = FreeCAD.newDocument("camera_cage")
    for name, shape in parts.items():
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "camera_cage_%s.stl" % name))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "camera_cage.FCStd"))
    # print copy: ring on the bed
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    sh = parts["cage"].copy()                                           # as drawn: the continuous ring (Z -3 to 0) is the lowest part, so it is on the bed and the posts rise from it
    bb = sh.BoundBox
    sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
    obj = doc.addObject("Part::Feature", "cage_print")
    obj.Shape = sh
    path = os.path.join(print_dir, "camera_cage_print.stl")
    Mesh.export([obj], path)
    m = Mesh.Mesh(path)
    print("print cage   %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength,
                                                                                       m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    # the dummy board with its retaining piece, for fit tests: back face on the bed (it is turned 45 degrees in the cage's insertion position; here it is square to the bed)
    sh = parts["board"].copy()
    bb = sh.BoundBox
    sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
    obj = doc.addObject("Part::Feature", "board_print")
    obj.Shape = sh
    path = os.path.join(print_dir, "camera_cage_board_dummy_print.stl")
    Mesh.export([obj], path)
    m = Mesh.Mesh(path)
    print("print board  %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (sh.BoundBox.XLength, sh.BoundBox.YLength, sh.BoundBox.ZLength,
                                                                                       m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    # checks against the flange CAD
    flange = load_flange()
    unit = {"cage": parts["cage"], "board": parts["board"], "screw heads": parts["screw_heads"]}
    print("final position:")
    for name, shape in unit.items():
        common = flange.common(shape).Volume
        print("  %-12s overlap %.3f mm3, closest distance %.2f mm" % (name, common, flange.distToShape(shape)[0] if common < 1e-6 else 0.0))
    print("turn from the inserted position (-45 degrees) to the final one, in 5 degree steps (overlap mm3 / closest mm, the parts that move):")
    worst = {}
    for deg in range(-45, 1, 5):
        row = []
        for name, shape in unit.items():
            s = turned(shape, deg)
            ov = flange.common(s).Volume
            dist = flange.distToShape(s)[0] if ov < 1e-6 else 0.0
            row.append("%s %.3f/%.2f" % (name.split()[0], ov, dist))
            worst[name] = min(worst.get(name, 1e9), dist if ov < 1e-6 else -1.0)
        print("  at %3d degrees: %s" % (deg, "; ".join(row)))
    print("insertion path at -45 degrees, the unit moved forward from 25 mm behind its place:")
    for dz in (-25.0, -20.0, -15.0, -10.0, -5.0, -2.0, 0.0):
        row = []
        for name, shape in unit.items():
            s = turned(shape, -45.0, dz)
            ov = flange.common(s).Volume
            row.append("%s %.3f/%.2f" % (name.split()[0], ov, flange.distToShape(s)[0] if ov < 1e-6 else 0.0))
        print("  dz %5.1f: %s" % (dz, "; ".join(row)))
    print("smallest clearance seen over the turn (negative = touching): " + ", ".join("%s %.2f" % (k, v) for k, v in worst.items()))
    # a document to look at in 3D: the parts in place with a copy of the flange
    view = FreeCAD.newDocument("camera_cage_view")
    for name, shape in (("flange_copy_vendor_geometry", flange), ("cage", parts["cage"]), ("board_and_retainer", parts["board"]),
                        ("screw_heads", parts["screw_heads"])):
        o = view.addObject("Part::Feature", name)
        o.Shape = shape
    view.recompute()
    view.saveAs(os.path.join(HERE, "camera_cage_view.FCStd"))
    print("saved camera_cage.FCStd and camera_cage_view.FCStd")


main()
