# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Not printed on its own: dock_halves.py builds the dock from this geometry.

Dock body with the transmitter coil holder: a small cradle that carries the camera housing's bulkhead end, holds the
wireless-charging transmitter coil under the tube with a 1.0 mm wall, and sits flat on a table. Two protrusions drop into the two lower
recesses of the camera bulkhead flange (at 225 and 315 degrees) and so fix the housing's roll and its position along the tube.

Dimensions are in mm, built by FreeCAD 1.1.4 in headless mode. Frame: X is the axis of the housing tube, with X = 0 at the flange's outer
face (the dock's near end) and X increasing into the housing; Y is horizontal; Z is up; the tube's axis is at the origin and the dock is
under it (-Z).

  cradle     concave surface of radius 29.2 mm (the tube's 29.0 mm outer radius plus 0.2 mm space), +-60 degrees about the bottom.
  base       flat, 34.7 mm below the tube axis, 59 mm wide, so the dock stands on a table with the coil on the downward side of the tube.
  pocket     coil slot 42.4 mm (coil OD 42.0 + 0.4) x 2.5 mm, 1.0 mm behind the cradle surface, closed underneath by a 2.0 mm floor, open
             at the far end (X = 71.9 mm, the cable end): the bent coil slides in along the tube, so there is no end wall and no centre post.
  tabs       two protrusions 2.3 mm thick (the flange recesses are 2.5 mm) and 12.8 mm wide (the recess walls are 13.5 mm apart), with R1.6 tip
             corners (the recess's inner corners are R1.6 fillets), tips 0.3 mm above the recess floor (r = 26.3 mm),
             at 45 degrees either side of the bottom, 3.5 to 5.9 mm from the flange's outer face (the recesses lie 3.5 to 6.0 mm from it).

The coil's centre is placed 45.95 mm from the recess plane, which puts it over the receiver coil in the clip (coil centre 29.2 mm from the
flange's inner face, the inner face being 16.75 mm beyond the recess centre).

Print with the near end (X = 0) flat on the bed, so the tube's axis is vertical: every layer is then an arc of the tube's contour, the 1.0 mm
wall is two clean curved perimeters, the coil slot opens upwards, and nothing needs supports except the short (2.9 mm) bridge under each tab.
Use a brim. Plain PETG or ASA: no carbon-fibre filament near the coil. The body is solid in this draft (to be lightened).

Run:  flatpak run --filesystem=<repo> --env=DOCK_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD tx_coil_holder.py
Writes tx_coil_holder.FCStd and the STL files into ../../exports/stl/dock/ (and print/ with the part oriented for the printer).
Prints fit checks against the tube and the flange model.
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

# ---- housing tube and flange (Blue Robotics CAD) -------------------------------------------------------------------------
TUBE_R = 29.0
TUBE_SPACE = 0.20             # radial space between the tube and the cradle surface
FACE_R = TUBE_R + TUBE_SPACE
FLANGE_LEN = 21.5             # flange length, inner face (local z = 0) to outer face
RECESS_Z0, RECESS_Z1 = 15.5, 18.0          # axial extent of the 45 degree recesses on the collar, from the inner face
RECESS_FLOOR_R = 26.0
RECESS_DEG = 45.0             # the lower recesses are at +-45 degrees from the bottom

# ---- transmitter coil (Alex, 2026-10-28) ----------------------------------------------------------------------------------
COIL_OD, COIL_ID = 42.0, 20.0
COIL_T = 2.5
COIL_FIT = 0.40               # diametral allowance of the pocket over the coil OD

# ---- receiver coil clip (to line the coils up) ------------------------------------------------------------------------------
RX_COIL_CENTRE_FROM_INNER_FACE = 29.2      # coil pocket X = 10 to 48.4 mm in rx_coil_clip.py
RX_COIL_FACE_R = 24.8                      # the clip's outer radius, with the coil flush to it

# ---- dock ---------------------------------------------------------------------------------------------------------------------
FRONT_WALL = 1.0              # between the tube and the coil (Alex, 2026-10-28)
FLOOR = 2.0                   # closes the underside of the pocket
CRADLE_HALF_DEG = 60.0
SIDE = 4.0                    # material beside the end of the cradle surface
POCKET_R_IN = FACE_R + FRONT_WALL
POCKET_R_OUT = POCKET_R_IN + COIL_T
BOTTOM_Z = -(POCKET_R_OUT + FLOOR)
POCKET_LEN = COIL_OD + COIL_FIT
MEAN_R = (POCKET_R_IN + POCKET_R_OUT) / 2.0
POCKET_HALF_DEG = math.degrees(POCKET_LEN / MEAN_R / 2.0)       # the coil's arc length on the mean radius
Y_EDGE = FACE_R * math.sin(math.radians(CRADLE_HALF_DEG))
Z_RIM = -FACE_R * math.cos(math.radians(CRADLE_HALF_DEG))
HALF_W = Y_EDGE + SIDE

# axial positions from the flange's outer face
RECESS_CENTRE_X = FLANGE_LEN - (RECESS_Z0 + RECESS_Z1) / 2.0           # 4.75 mm
RECESS_X0, RECESS_X1 = FLANGE_LEN - RECESS_Z1, FLANGE_LEN - RECESS_Z0  # 3.5 to 6.0 mm
INNER_FACE_X = FLANGE_LEN                                              # the flange's inner face
COIL_CENTRE_X = INNER_FACE_X + RX_COIL_CENTRE_FROM_INNER_FACE
SLOT_X0 = COIL_CENTRE_X - POCKET_LEN / 2.0
LENGTH = COIL_CENTRE_X + POCKET_LEN / 2.0     # the far end is the open end of the slot

TAB_T = (RECESS_X1 - RECESS_X0) - 0.20        # 0.1 mm each side in the recess
TAB_W = 12.8                                   # the recess walls are 13.5 mm apart (CAD): 0.35 mm each side holds the roll
TAB_CORNER_R = 1.6                             # the recess's inner corners are R1.6 fillets (CAD); the tip corners are rounded to match
TAB_TIP_R = RECESS_FLOOR_R + 0.30
TAB_OUT_R = FACE_R + 0.8                       # runs into the body


def cyl_x(r, x0, x1, y=0.0, z=0.0):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def sector_x(x0, x1, half_deg, r_big=45.0):
    """Wedge about the bottom (-Z), +-half_deg, extruded along X."""
    pts = [V(x0, 0, 0)]
    n = max(4, int(half_deg * 2 / 4))
    for i in range(n + 1):
        phi = math.radians(-half_deg + 2 * half_deg * i / n)
        pts.append(V(x0, r_big * math.sin(phi), -r_big * math.cos(phi)))
    pts.append(V(x0, 0, 0))
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def annulus_sector(r_in, r_out, x0, x1, half_deg):
    ring = cyl_x(r_out, x0, x1).cut(cyl_x(r_in, x0 - 1, x1 + 1))
    return ring.common(sector_x(x0 - 0.5, x1 + 0.5, half_deg))


def body_profile():
    """Cross-section: flat base, vertical sides, and the concave cradle surface between the two rim points."""
    a = V(0, -HALF_W, BOTTOM_Z)
    b = V(0, HALF_W, BOTTOM_Z)
    c = V(0, HALF_W, Z_RIM)
    d = V(0, Y_EDGE, Z_RIM)
    e = V(0, -Y_EDGE, Z_RIM)
    f = V(0, -HALF_W, Z_RIM)
    edges = [Part.LineSegment(a, b).toShape(), Part.LineSegment(b, c).toShape(), Part.LineSegment(c, d).toShape(),
             Part.Arc(d, V(0, 0, -FACE_R), e).toShape(), Part.LineSegment(e, f).toShape(), Part.LineSegment(f, a).toShape()]
    return Part.Face(Part.Wire(edges))


def make_tab(sign):
    """A tab that stands radially from the cradle surface towards the axis, at sign * 45 degrees from the bottom. Its profile (seen along the
    tube) is a flat tip with rounded corners, so it nests in the recess whose inner corners are R1.6 fillets."""
    half = TAB_W / 2.0
    rc = TAB_CORNER_R
    x0 = RECESS_CENTRE_X - TAB_T / 2.0
    k = math.sqrt(0.5)

    def p(y, z):
        return V(x0, y, z)
    # drawn at the bottom, where the radial direction is -Z; the tip (closest to the axis) is the upper edge
    a_ = p(-half, -TAB_OUT_R)
    b_ = p(-half, -(TAB_TIP_R + rc))
    m1 = p(-(half - rc) - rc * k, -(TAB_TIP_R + rc) + rc * k)
    c_ = p(-(half - rc), -TAB_TIP_R)
    d_ = p(half - rc, -TAB_TIP_R)
    m2 = p((half - rc) + rc * k, -(TAB_TIP_R + rc) + rc * k)
    e_ = p(half, -(TAB_TIP_R + rc))
    f_ = p(half, -TAB_OUT_R)
    edges = [Part.LineSegment(a_, b_).toShape(), Part.Arc(b_, m1, c_).toShape(), Part.LineSegment(c_, d_).toShape(),
             Part.Arc(d_, m2, e_).toShape(), Part.LineSegment(e_, f_).toShape(), Part.LineSegment(f_, a_).toShape()]
    prism = Part.Face(Part.Wire(edges)).extrude(V(TAB_T, 0, 0))
    prism.rotate(V(0, 0, 0), V(1, 0, 0), sign * RECESS_DEG)
    return prism


def make_dock(tabs=True):
    body = body_profile().extrude(V(LENGTH, 0, 0))
    body = body.cut(annulus_sector(POCKET_R_IN, POCKET_R_OUT, SLOT_X0, LENGTH + 1.0, POCKET_HALF_DEG))
    if tabs:
        for s in (-1, 1):
            body = body.fuse(make_tab(s))
    return body.removeSplitter()


def to_print_frame(shape):
    """The near end (X = 0) on the bed: Z_p = X, X_p = Y, Y_p = Z."""
    m = FreeCAD.Matrix(0, 1, 0, 0,
                       0, 0, 1, 0,
                       1, 0, 0, 0,
                       0, 0, 0, 1)
    s = shape.copy()
    s.transformShape(m)
    return s


def flange_in_dock_frame(solid):
    """The flange's own frame (Z outwards from the inner face, X horizontal, Y up) to the dock frame (X inwards from the outer face)."""
    m = FreeCAD.Matrix(0, 0, -1, FLANGE_LEN,   # X_d = FLANGE_LEN - Z_f
                       1, 0, 0, 0,             # Y_d = X_f
                       0, 1, 0, 0,             # Z_d = Y_f
                       0, 0, 0, 1)
    s = solid.copy()
    s.transformShape(m)
    return s


def main():
    os.makedirs(OUT_STL, exist_ok=True)
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    dock = make_dock()
    doc = FreeCAD.newDocument("tx_coil_holder")
    obj = doc.addObject("Part::Feature", "tx_coil_holder")
    obj.Shape = dock
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "tx_coil_holder.FCStd"))
    for name, shape in (("tx_coil_holder", dock), ("tx_coil_holder_print", to_print_frame(dock))):
        o = doc.addObject("Part::Feature", name + "_x")
        o.Shape = shape
        path = os.path.join(OUT_STL, "print", name + ".stl") if name.endswith("_print") else os.path.join(OUT_STL, name + ".stl")
        Mesh.export([o], path)
        m = Mesh.Mesh(path)
        bb = shape.BoundBox
        print("%-22s %5.1f x %5.1f x %5.1f mm; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    print("dock: valid=%s solids=%d volume %.0f mm3 (about %.0f g at 1.27 g/cm3); length %.1f mm, width %.1f mm, base %.1f mm below the axis" % (
        dock.isValid(), len(dock.Solids), dock.Volume, dock.Volume * 1.27e-3, LENGTH, 2 * HALF_W, -BOTTOM_Z))
    print("cradle radius %.2f mm (tube %.2f, space %.2f); front wall %.2f; pocket radii %.2f to %.2f mm, %.1f mm wide, X = %.1f to %.1f (open end)" % (
        FACE_R, TUBE_R, TUBE_SPACE, FRONT_WALL, POCKET_R_IN, POCKET_R_OUT, POCKET_LEN, SLOT_X0, LENGTH))
    print("tabs: %.1f mm thick, %.1f mm wide, centred %.2f mm from the flange's outer face, tips at r = %.2f mm" % (
        TAB_T, TAB_W, RECESS_CENTRE_X, TAB_TIP_R))
    print("coil centre %.2f mm from the flange's outer face; %.2f mm from the recess plane" % (COIL_CENTRE_X, COIL_CENTRE_X - RECESS_CENTRE_X))
    tube = cyl_x(TUBE_R, -5.0, LENGTH + 5.0)
    plain = make_dock(tabs=False)
    print("body without the tabs: overlap with the tube %.3f mm3, closest distance %.2f mm (the tabs stand inside r = %.1f mm in the flange recesses, where there is no tube)" % (
        plain.common(tube).Volume, plain.distToShape(tube)[0], TUBE_R))
    print("gap between the coil faces (receiver clip face at r = %.1f mm, pocket floor at r = %.2f mm): %.2f mm" % (
        RX_COIL_FACE_R, POCKET_R_IN, POCKET_R_IN - RX_COIL_FACE_R))
    try:
        fdoc = FreeCAD.openDocument(FLANGE_FILE)
        solid = [o for o in fdoc.Objects if getattr(o, "Shape", None) is not None and not o.Shape.isNull() and o.Shape.Solids][0].Shape
        fl = flange_in_dock_frame(solid)
        print("overlap with the flange model: %.3f mm3 (0 = clear); closest distance %.2f mm" % (dock.common(fl).Volume, dock.distToShape(fl)[0]))
        for s in (-1, 1):
            tab = make_tab(s)
            print("tab at %+d deg: overlap with the flange %.3f mm3, distance to it %.2f mm" % (
                s * 45, tab.common(fl).Volume, tab.distToShape(fl)[0]))
    except Exception as e:
        print("flange check skipped: %s" % e)


main()
