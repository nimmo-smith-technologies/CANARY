# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Not printed on its own any more: camera_housing_mount.py builds this clip into the camera mount (it reads this file for the geometry), so there is no separate STL.

Receiver coil clip for the camera housing: a curved shell that screws to the two lower M3 holes on the inner face of the camera
bulkhead flange (Blue Robotics BR-102922-004) and holds the wireless-charging receiver coil against the bottom of the tube bore.

Dimensions are in mm, built by FreeCAD 1.1.4 in headless mode. Clip frame: X is the axis of the housing, measured from the flange's
inner face (X = 0) towards the window flange; Y is horizontal (along the flange lugs); Z is up. The coil sits at the bottom (-Z).

  shell      annular sector of the 50.0 mm bore (CAD value; outer radius 24.8 mm, 0.2 mm radial space), +-51.5 degrees about the bottom,
             from X = 0 to 50 mm (48.4 mm of pocket and a 1.6 mm end wall; the coil's leads leave up the side of the housing).
  feet       two 8 mm pads at the lower flange holes (Y = +-15.2, Z = -15.2) with an M3 clearance hole (3.6 mm); the head seat is
             2.8 mm from the flange face and the remaining 2.8 mm is the clip's plate. An M3 x 10 truss screw threads about 7 mm into
             the flange's 10.7 mm deep holes.
  head slots from each head seat to the far end of the clip, 5.8 mm wide (the head is 5.3 mm) and open towards the bore wall, so the
             screws drop in from the far end of the clip and a driver reaches them. The slots cut away the shell beside the pocket
             (the shell is about +-37 degrees wide beyond the seats); the coil's edges overhang them and the boss holds the coil.
  pocket     38.4 mm (coil OD 38.0 + 0.4) x 2.5 mm deep, open to the bore wall so there is no plastic between the coil and the tube,
             from X = 10 mm (the coil's distance from the aluminium flange) to 48.4 mm, with a boss in the coil's 20.4 mm centre hole.

The upper two flange holes are left free for the camera-housing PCB holder. The coil is held in its pocket by the boss and a strip
of Kapton tape or a dab of adhesive. Print with the X = 0 face flat on the bed (the mating face), in plain PETG or ASA: no
carbon-fibre filament near the coil. The battery must start at X = 50 mm or later.

Run:  flatpak run --filesystem=<repo> --env=DOCK_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD rx_coil_clip.py
Writes rx_coil_clip.FCStd and the STL files into ../../exports/stl/dock/ (and print/ with the part oriented for the printer).
Prints fit checks against the flange model and the bore.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("DOCK_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "dock"))
FLANGE_FILE = os.path.normpath(os.path.join(HERE, "..", "..", "vendor", "blue-robotics", "BR-102922-004_Rev_3.FCStd"))

# ---- housing (from the Blue Robotics CAD, camera housing) ----------------------------------------------------------------
BORE_R = 25.0                 # tube bore radius (CAD value; the layout study assumed 24.0 at the tolerance minimum)
SPACE = 0.20                  # radial space between the clip and the bore
SHELL_R_OUT = BORE_R - SPACE
HOLE_Y = 15.2                 # flange M3 holes at (+-15.2, +-15.2); the lower two are used
HOLE_Z = -15.2

# ---- receiver coil (measured by Alex, 2026-10-28) ------------------------------------------------------------------------
COIL_OD, COIL_ID, COIL_T = 38.0, 20.4, 2.5      # thickness 2.3 measured; 2.5 allowed (Alex, 2026-11-20)
COIL_FIT = 0.40               # diametral allowance of the pocket over the coil OD
COIL_X0 = 10.0                # start of the pocket, from the flange's inner face (distance from the aluminium)

# ---- clip -------------------------------------------------------------------------------------------------------------------
SKIN = 1.2                    # shell thickness under the coil
POCKET_R_IN = SHELL_R_OUT - COIL_T          # pocket floor radius (coil outer face flush with the shell outer face)
SHELL_R_IN = POCKET_R_IN - SKIN
POCKET_LEN = COIL_OD + COIL_FIT
POCKET_X1 = COIL_X0 + POCKET_LEN
MEAN_R = (POCKET_R_IN + SHELL_R_OUT) / 2.0
POCKET_HALF_DEG = math.degrees((COIL_OD + COIL_FIT) / MEAN_R / 2.0)   # the coil's arc length on the mean radius
SHELL_HALF_DEG = POCKET_HALF_DEG + 5.0      # ends inside the head slots' outer edge (51.7 deg), so no sliver is left
END_WALL = 1.6                # keeps the coil from sliding out of the far end of the pocket
SHELL_END_X = POCKET_X1 + END_WALL
LEAD_NOTCH_W = 4.0            # the coil's leads leave over the end wall, towards the battery
BOSS_D = COIL_ID - 0.40       # 0.2 mm radial clearance in the coil's centre hole
BOSS_TOP_R = POCKET_R_IN + 1.8              # stays inside the coil thickness
PAD_D = 8.0
PAD_T = 5.0
SCREW_CLEAR_D = 3.6           # M3 clearance
SCREW_HEAD_D = 5.3            # M3 truss head (measured by Alex)
HEAD_SLOT_W = SCREW_HEAD_D + 0.5      # width of the head slots: 0.25 mm each side of the head
HEAD_SEAT_X = 2.8             # distance of the head seat from the flange face


def cyl_x(r, x0, x1, y=0.0, z=0.0):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_z(d, z0, z1, x, y):
    return Part.makeCylinder(d / 2.0, z1 - z0, V(x, y, z0), V(0, 0, 1))


def sector_x(x0, x1, half_deg, r_big=40.0):
    """Wedge about the bottom (-Z), +-half_deg, extruded along X: a polygon from the axis out to r_big."""
    pts = [V(x0, 0, 0)]
    n = max(4, int(half_deg * 2 / 4))
    for i in range(n + 1):
        phi = math.radians(-half_deg + 2 * half_deg * i / n)
        pts.append(V(x0, r_big * math.sin(phi), -r_big * math.cos(phi)))
    pts.append(V(x0, 0, 0))
    face = Part.Face(Part.makePolygon(pts))
    return face.extrude(V(x1 - x0, 0, 0))


def annulus_sector(r_in, r_out, x0, x1, half_deg):
    ring = cyl_x(r_out, x0, x1).cut(cyl_x(r_in, x0 - 1, x1 + 1))
    return ring.common(sector_x(x0 - 0.5, x1 + 0.5, half_deg))


def head_slot(sy):
    """Slot for the screw head and driver: the head's circle at the flange hole, running to the far end of the clip and open outwards."""
    cy, cz = sy * HOLE_Y, HOLE_Z
    n = math.hypot(cy, cz)
    uy, uz = cy / n, cz / n                    # outwards (away from the housing axis)
    py, pz = -uz, uy
    w, length = HEAD_SLOT_W / 2.0, 6.0
    pts = [V(HEAD_SEAT_X, cy + py * w, cz + pz * w), V(HEAD_SEAT_X, cy - py * w, cz - pz * w),
           V(HEAD_SEAT_X, cy - py * w + uy * length, cz - pz * w + uz * length),
           V(HEAD_SEAT_X, cy + py * w + uy * length, cz + pz * w + uz * length)]
    pts.append(pts[0])
    prism = Part.Face(Part.makePolygon(pts)).extrude(V(SHELL_END_X + 1.0 - HEAD_SEAT_X, 0, 0))
    return prism.fuse(cyl_x(w, HEAD_SEAT_X, SHELL_END_X + 1.0, cy, cz))


def make_clip():
    body = annulus_sector(SHELL_R_IN, SHELL_R_OUT, 0.0, SHELL_END_X, SHELL_HALF_DEG)
    # feet at the lower flange holes, clipped to the shell's outer radius
    for sy in (-1, 1):
        pad = cyl_x(PAD_D / 2.0, 0.0, PAD_T, sy * HOLE_Y, HOLE_Z).common(cyl_x(SHELL_R_OUT, -1, PAD_T + 1))
        body = body.fuse(pad)
    # coil pocket (open to the wall) and the boss in the coil's centre hole
    # the pocket's far end slopes 1.1 : 1 (from the floor, X = POCKET_X1, to the bore wall, further on) so that the end wall prints without support: it is a wedge, 1.6 mm thick at the floor
    r_top = SHELL_R_OUT + 2.0
    pw = Part.makePolygon([V(x, r, 0) for x, r in ((COIL_X0, POCKET_R_IN), (POCKET_X1, POCKET_R_IN), (POCKET_X1 + (r_top - POCKET_R_IN) * 1.1, r_top), (COIL_X0, r_top), (COIL_X0, POCKET_R_IN))])
    pocket = Part.Face(pw).revolve(V(0, 0, 0), V(1, 0, 0), 360).common(sector_x(COIL_X0 - 0.5, POCKET_X1 + 4.0, POCKET_HALF_DEG))
    body = body.cut(pocket)
    cx = COIL_X0 + POCKET_LEN / 2.0
    ring = cyl_x(BOSS_TOP_R, COIL_X0, POCKET_X1).cut(cyl_x(POCKET_R_IN - 0.3, COIL_X0 - 1.0, POCKET_X1 + 1.0))
    boss = ring.common(cyl_z(BOSS_D, -BOSS_TOP_R - 1.0, -10.0, cx, 0.0))   # the bottom of the ring only: from the pocket floor out to the boss top
    body = body.fuse(boss)
    # (no notch in the end wall: the leads leave up the side of the housing, 2026-11-20)
    # screw holes through the plate, and the head slots to the far end
    for sy in (-1, 1):
        body = body.cut(cyl_x(SCREW_CLEAR_D / 2.0, -1.0, HEAD_SEAT_X + 0.1, sy * HOLE_Y, HOLE_Z))
        body = body.cut(head_slot(sy))
    return body


def to_flange_frame(shape):
    """Clip frame (X axial inwards, Y horizontal, Z up) to the flange's own frame (Z outwards, X horizontal, Y up)."""
    m = FreeCAD.Matrix(0, 1, 0, 0,   # X_f = Y
                       0, 0, 1, 0,   # Y_f = Z
                       -1, 0, 0, 0,  # Z_f = -X
                       0, 0, 0, 1)
    s = shape.copy()
    s.transformShape(m)
    return s


def to_print_frame(shape):
    """Mating face (X = 0) on the bed: Z_p = X, X_p = Y, Y_p = Z."""
    m = FreeCAD.Matrix(0, 1, 0, 0,
                       0, 0, 1, 0,
                       1, 0, 0, 0,
                       0, 0, 0, 1)
    s = shape.copy()
    s.transformShape(m)
    return s


def main():
    os.makedirs(OUT_STL, exist_ok=True)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    clip = make_clip()
    doc = FreeCAD.newDocument("rx_coil_clip")
    obj = doc.addObject("Part::Feature", "rx_coil_clip")
    obj.Shape = clip
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "rx_coil_clip.FCStd"))
    for name, shape in (("rx_coil_clip", clip), ("rx_coil_clip_print", to_print_frame(clip))):
        o = doc.addObject("Part::Feature", name + "_x")
        o.Shape = shape
        path = os.path.join(OUT_STL, "print", name + ".stl") if name.endswith("_print") else os.path.join(OUT_STL, name + ".stl")
        Mesh.export([o], path)
        m = Mesh.Mesh(path)
        bb = shape.BoundBox
        print("%-22s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    print("clip: valid=%s solids=%d volume %.0f mm3 (about %.1f g at 1.27 g/cm3)" % (
        clip.isValid(), len(clip.Solids), clip.Volume, clip.Volume * 1.27e-3))
    r = max(math.hypot(v.Y, v.Z) for v in clip.Vertexes)
    print("largest radius of any vertex %.2f mm (bore %.2f mm, so %.2f mm of space)" % (r, BORE_R, BORE_R - r))
    print("pocket: X %.1f to %.1f mm, floor radius %.2f mm, half angle %.1f deg; shell half angle %.1f deg; coil gap to flange %.1f mm"
          % (COIL_X0, POCKET_X1, POCKET_R_IN, POCKET_HALF_DEG, SHELL_HALF_DEG, COIL_X0))
    # the screws: the M3 shank through the plate and the head dropped in from the far end must meet no plastic
    for sy in (-1, 1):
        shank = cyl_x(1.5, -10.0, HEAD_SEAT_X, sy * HOLE_Y, HOLE_Z)
        head = cyl_x(SCREW_HEAD_D / 2.0, HEAD_SEAT_X, SHELL_END_X + 5.0, sy * HOLE_Y, HOLE_Z)
        print("screw at Y=%+.1f: shank overlap %.3f mm3, head path overlap %.3f mm3 (0 = clear)" % (
            sy * HOLE_Y, clip.common(shank).Volume, clip.common(head).Volume))
    # overlap with the flange (clip pads sit on the mating face; 0 means no penetration)
    try:
        fdoc = FreeCAD.openDocument(FLANGE_FILE)
        solid = [o for o in fdoc.Objects if getattr(o, "Shape", None) is not None and not o.Shape.isNull() and o.Shape.Solids][0].Shape
        cf = to_flange_frame(clip)
        print("overlap with the flange model: %.3f mm3 (0 = just touching)" % cf.common(solid).Volume)
        bb = cf.BoundBox
        print("clip in the flange frame: Z from %.2f to %.2f mm (the flange's inner face is Z = 0, the housing is at negative Z)" % (bb.ZMin, bb.ZMax))
    except Exception as e:
        print("flange check skipped: %s" % e)


main()
