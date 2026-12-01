# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Cuvette holder for the flange trough (flange_trough.py): holds a 10 mm path glass cuvette (outside 12.25 along the optical axis, 12.50 across, 45 high, open top) in a main groove of the trough,
between the open laser and camera flanges, with the imaged height (the optical axis) half way up the cuvette. For recording holograms of small animals in water without the housings' windows.

The holder is a stand-in for a flange. It is lowered into the groove from above and found by the trough, as a flange is:

  key      a half disc of r 29.0 (the flange collar's radius), 8.0 thick, in the groove (8.2 wide): sets its place along the axis (+-0.1) and, with the groove's half-round, its place across and in height
  lugs     two tabs in the groove's lug slots, as a flange's lugs: they stop it rolling about the axis (the cuvette then stays upright)
  body     a half cylinder of r 25.47 (the flange insert's radius; the trough's land is 25.67), 17.65 long, centred on the groove, resting on the lands beside it; its top is flush with the trough
           walls (the flanges' mid-height, the optical axis). The cuvette's pocket is cut into it from the top.

The pocket is the cuvette's outside size plus 0.2 clearance a side. The cuvette stands on a ledge (1.5 wide, all round the pocket) at 22.5 below the axis, half the cuvette's height, so its imaged height
is half way up whatever the cuvette's exact height. Vertical ribs (0.3 proud) on the pocket's camera-side wall and on its -Y wall press the cuvette lightly against the laser-side wall and the +Y wall:
that sets its place (the same at every insertion; its distance from the sensor is 0.4 mm more than if it stood against the camera-side wall).  A notch in both X walls (11 wide, its sides to 14 below the axis and its floor a 45 degree point in the middle, 19.5 below it) leaves the beam (10.1 mm at 1/e^2) a clear path through the cuvette's 10 mm inner width.
The pocket's top edges are flared (lead-in) so that the cuvette slides in from above. A C is embossed on the camera-side end face.

Frame: X is the optical axis, light towards +X (the laser at -X, the camera at +X), 0 at the groove's mid-plane; Y is horizontal; Z is up with the axis at Z = 0 (the trough walls' top).
Printed with its top face (Z = 0) flat on the bed (decided 2026-11-27): the dome of the half-disc body is the top of the print, the lugs lie on the bed and the key is a raised band on the dome, so nothing
needs support: the ledge overhangs 1.5 mm, the notches' pointed floors are at 45 degrees, and the square hole through the floor under the ledge leaves nothing to bridge.

All sizes are parameters below; the clearances are the first values to tune on a test print. The fit check against the trough and flanges reads flange_trough.FCStd and flange_trough_view.FCStd
(run flange_trough.py first); the grooves are numbered on the trough, the holder goes in main groove 5 with the laser flange in groove 3 and the camera flange in groove 6.

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD cuvette_holder.py
Writes cuvette_holder.FCStd (the holder, a model of the cuvette and the trough with the flanges in place) and cuvette_holder.stl into ../../exports/stl/test-jigs/ (print copy in print/).
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))

# ---- the trough (flange_trough.py) -------------------------------------------------------------------------------------------
COLLAR_R, COLLAR_LEN, INSERT_R = 29.0, 7.9, 25.47
LUG_R, LUG_HALF_H = 31.75, 7.1
FIT = 0.2
GROOVE_W = COLLAR_LEN + 0.3                      # 8.2
LAND_R = INSERT_R + FIT
SLOT_OUT = LUG_R + 0.5
WINDOW_T, D_NOMINAL, SEP_STEPS, N_GROOVES, MARGIN = 6.35, 50.0, 3, 8, 16.0
PITCH = (D_NOMINAL + 2.0 * WINDOW_T + COLLAR_LEN) / SEP_STEPS
GROOVE_X = [MARGIN + k * PITCH for k in range(N_GROOVES)]
WINDOW_FACE_Z, SENSOR_Z = 21.5, 15.0
HOLDER_GROOVE, LASER_GROOVE, CAMERA_GROOVE = 5, 3, 6

# ---- the cuvette (measured, 2026-11-27) --------------------------------------------------------------------------------------
CUV_X, CUV_Y, CUV_H = 12.25, 12.50, 45.0          # outside: along the optical axis, across it, height
CUV_PATH = 10.0                                   # inside width along the axis (and assumed across it)
IMAGED_FRACTION = 0.5                             # the optical axis's height above the cuvette's outside bottom, as a fraction of its height

# ---- the holder -------------------------------------------------------------------------------------------------------------
KEY_W = GROOVE_W - 0.2                            # in the groove, 0.1 free each side
KEY_R = COLLAR_R
BODY_R = INSERT_R
LUG_OUT = LUG_R - 0.15                            # the lugs end short of the slot's wall (SLOT_OUT)
POCKET_CLEAR = 0.2                                # a side
WALL = 2.5                                        # round the pocket
LEDGE = 1.5                                       # the ledge the cuvette stands on (its width); below it a square hole goes through the floor
RIB_H, RIB_W = 0.3, 0.8                           # the ribs that press the cuvette against the camera-side and +Y walls
NOTCH_Y, NOTCH_DEPTH = 5.5, 14.0                   # the beam's clear path in the X walls: half width, depth of the notch's sides; its floor is a 45 degree point in the middle, 5.5 deeper (self-supporting when printed top face down)
MARK_SIZE, MARK_H = 10.0, 0.6                      # the C on the camera-side end face: font size (capitals about 7 high) and how far it stands proud
MARK_YZ = (15.0, -11.0)                            # its centre on that face                  # the beam's clear path in the X walls: half width, depth below the axis
FLARE = 1.0                                       # lead-in at the pocket's top edges
ENGRAVE = 0.4

POCK_HX = CUV_X / 2.0 + POCKET_CLEAR
POCK_HY = CUV_Y / 2.0 + POCKET_CLEAR
BODY_HX = POCK_HX + WALL
BODY_HY = POCK_HY + WALL
FLOOR_Z = -CUV_H * IMAGED_FRACTION                # the ledge's top: the cuvette's bottom stands here


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, 0, 0), V(1, 0, 0))


def lower_half(shape):
    return shape.common(box(-100.0, 100.0, -100.0, 100.0, -100.0, 0.0))


def rect_wire(hx, hy, z):
    return Part.makePolygon([V(-hx, -hy, z), V(hx, -hy, z), V(hx, hy, z), V(-hx, hy, z), V(-hx, -hy, z)])


def make_holder():
    s = lower_half(cyl_x(-BODY_HX, BODY_HX, BODY_R))                                           # the body
    s = s.fuse(lower_half(cyl_x(-KEY_W / 2.0, KEY_W / 2.0, KEY_R)))                           # the key in the groove
    for sy in (1, -1):                                                                         # the lugs in the slots
        y0, y1 = sorted((sy * (BODY_R - 1.0), sy * LUG_OUT))
        s = s.fuse(box(-KEY_W / 2.0, KEY_W / 2.0, y0, y1, -LUG_HALF_H, 0.0))
    s = s.removeSplitter()
    # the pocket, the sump under the ledge, the notches for the beam, the lead-in
    s = s.cut(box(-POCK_HX, POCK_HX, -POCK_HY, POCK_HY, FLOOR_Z, 1.0))
    s = s.cut(box(-POCK_HX + LEDGE, POCK_HX - LEDGE, -POCK_HY + LEDGE, POCK_HY - LEDGE, -KEY_R - 1.0, FLOOR_Z + 0.01))      # a square hole through the floor below the ledge: nothing to bridge, and a spill drains
    # the ribs: two on the camera-side wall (in the strips beside the notch) and two on the -Y wall; they stand RIB_H into the pocket
    ribs = [box(POCK_HX - RIB_H, POCK_HX + 0.1, sy * (NOTCH_Y + 0.05) if sy > 0 else -(NOTCH_Y + 0.05) - RIB_W,
                (NOTCH_Y + 0.05) + RIB_W if sy > 0 else -(NOTCH_Y + 0.05), FLOOR_Z, 0.0) for sy in (1, -1)]
    ribs += [box(cx - 0.5, cx + 0.5, -POCK_HY - 0.1, -POCK_HY + RIB_H, FLOOR_Z, 0.0) for cx in (-3.5, 3.5)]
    s = s.fuse(ribs).removeSplitter()
    pts = [V(-BODY_HX - 1.0, -NOTCH_Y, 1.0), V(-BODY_HX - 1.0, NOTCH_Y, 1.0), V(-BODY_HX - 1.0, NOTCH_Y, -NOTCH_DEPTH), V(-BODY_HX - 1.0, 0.0, -NOTCH_DEPTH - NOTCH_Y), V(-BODY_HX - 1.0, -NOTCH_Y, -NOTCH_DEPTH)]
    s = s.cut(Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(2 * BODY_HX + 2.0, 0, 0)))      # the notch through both X walls: its floor a point in the middle
    flare = Part.makeLoft([rect_wire(POCK_HX + FLARE, POCK_HY + FLARE, 0.0), rect_wire(POCK_HX - RIB_H, POCK_HY - RIB_H, -(FLARE + RIB_H))], True)
    s = s.cut(flare).cut(box(-POCK_HX - FLARE, POCK_HX + FLARE, -POCK_HY - FLARE, POCK_HY + FLARE, 0.0, 1.0))
    return s.fuse(camera_mark()).removeSplitter()


def camera_mark():
    """A C embossed on the camera-side end face (X = +BODY_HX), upright and reading from the camera side."""
    font = next((f for f in ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(f)), None)
    assert font, "no font for the C"
    wires = [Part.Face(w) for w in Part.makeWireString("C", font, MARK_SIZE, 0)[0]]
    wires.sort(key=lambda f: -f.Area)
    glyph = wires[0]
    for hole in wires[1:]:
        glyph = glyph.cut(hole)
    bb = glyph.BoundBox
    glyph.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, 0))
    prism = glyph.extrude(V(0, 0, MARK_H + 0.5))                                   # local (u, v, w) -> (Y, Z, X): upright, reading towards +Y when seen from +X
    prism = prism.transformGeometry(FreeCAD.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1))
    prism.translate(V(BODY_HX - 0.5, MARK_YZ[0], MARK_YZ[1]))
    return prism


def make_cuvette():
    """The cuvette as a block standing on the ledge, against the laser-side and +Y walls (as the ribs press it), centred on the optical axis's height."""
    return box(-POCK_HX, -POCK_HX + CUV_X, POCK_HY - CUV_Y, POCK_HY, FLOOR_Z, FLOOR_Z + CUV_H)


def vol(a, b):
    return a.common(b).Volume


def open_shape(fname, obj):
    doc = FreeCAD.openDocument(os.path.join(HERE, fname))
    shape = doc.getObject(obj).Shape.copy()
    FreeCAD.closeDocument(doc.Name)
    return shape


def main():
    holder, cuvette = make_holder(), make_cuvette()
    assert holder.isValid() and len(holder.Solids) == 1
    bb = holder.BoundBox
    print("holder: valid %s, volume %.0f mm3 (%.1f g at 1.3 g/cm3), X %.2f to %.2f, Y %.2f to %.2f, Z %.2f to %.2f" % (
        holder.isValid(), holder.Volume, holder.Volume * 1.3e-3, bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))
    print("pocket %.2f x %.2f (the cuvette %.2f x %.2f, %.2f clearance a side; the ribs close it to %.2f x %.2f), ledge top %.2f below the axis (the cuvette's height %.1f, imaged at %.0f %%), "
          "through hole %.2f x %.2f" % (
              2 * POCK_HX, 2 * POCK_HY, CUV_X, CUV_Y, POCKET_CLEAR, 2 * POCK_HX - RIB_H, 2 * POCK_HY - RIB_H, -FLOOR_Z, CUV_H, 100 * IMAGED_FRACTION,
              2 * (POCK_HX - LEDGE), 2 * (POCK_HY - LEDGE)))
    print("cuvette against the laser-side and +Y walls: overlap with the holder %.3f mm3; free to the camera-side wall %.2f, to the -Y wall %.2f (the ribs stand %.2f into it)" % (
        vol(holder, cuvette), 2 * POCK_HX - CUV_X, 2 * POCK_HY - CUV_Y, RIB_H))
    beam = Part.makeCylinder(5.05, 60.0, V(-30.0, 0, 0), V(1, 0, 0))
    inner = box(-CUV_PATH / 2.0, CUV_PATH / 2.0, -CUV_PATH / 2.0, CUV_PATH / 2.0, FLOOR_Z, FLOOR_Z + CUV_H)
    print("a 10.1 mm beam along the axis meets the holder in %.3f mm3 (must be 0); the cuvette's inner width %.1f is inside the notch (%.1f wide)" % (vol(holder, beam), CUV_PATH, 2 * NOTCH_Y))

    trough = open_shape("flange_trough.FCStd", "trough")
    view = FreeCAD.openDocument(os.path.join(HERE, "flange_trough_view.FCStd"))
    laser = view.getObject("laser_flange_vendor_geometry").Shape.copy()
    camera = view.getObject("camera_flange_vendor_geometry").Shape.copy()
    FreeCAD.closeDocument(view.Name)
    assert abs(trough.BoundBox.XMax - (GROOVE_X[-1] + MARGIN)) < 0.01, "the trough is not the one this script was written for: update the constants"
    laser.translate(V((LASER_GROOVE - 0) * PITCH, 0, 0))                    # the view has the laser flange in groove 0 and the camera flange in groove 3
    camera.translate(V((CAMERA_GROOVE - SEP_STEPS) * PITCH, 0, 0))
    placed = holder.copy()
    placed.translate(V(GROOVE_X[HOLDER_GROOVE], 0, 0))
    cuv = cuvette.copy()
    cuv.translate(V(GROOVE_X[HOLDER_GROOVE], 0, 0))
    print("in groove %d of the trough: overlap with the trough %.3f mm3 (must be 0), closest %.3f mm; with the laser flange (groove %d) %.3f, closest %.1f mm; with the camera flange (groove %d) %.3f, closest %.1f mm" % (
        HOLDER_GROOVE, vol(placed, trough), placed.distToShape(trough)[0], LASER_GROOVE, vol(placed, laser), placed.distToShape(laser)[0],
        CAMERA_GROOVE, vol(placed, camera), placed.distToShape(camera)[0]))
    # distances along the axis
    face_l = GROOVE_X[LASER_GROOVE] + COLLAR_LEN / 2.0
    face_c = GROOVE_X[CAMERA_GROOVE] - COLLAR_LEN / 2.0
    sensor = face_c + (WINDOW_FACE_Z - SENSOR_Z)
    xc = GROOVE_X[HOLDER_GROOVE]
    near, far = xc - POCK_HX + CUV_X, xc - POCK_HX                          # the cuvette's outside faces (camera side, laser side), against the laser-side wall
    print("flange faces (no windows) %.2f mm apart (the windows' outer faces would be %.2f with the windows); cuvette's camera-side outside face %.2f mm from the camera flange's face and %.2f from the "
          "sensor, its laser-side face %.2f mm from the laser flange's face; the water (%.1f mm path, glass %.3f thick) is %.2f to %.2f mm from the sensor" % (
              face_c - face_l, face_c - face_l - 2 * WINDOW_T, face_c - near, sensor - near, far - face_l, CUV_PATH, (CUV_X - CUV_PATH) / 2.0,
              sensor - (near - (CUV_X - CUV_PATH) / 2.0), sensor - (far + (CUV_X - CUV_PATH) / 2.0)))

    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("cuvette_holder")
    for name, shape in (("cuvette_holder", holder), ("cuvette_model", cuvette)):
        o = doc.addObject("Part::Feature", name)
        o.Shape = shape
    doc.recompute()
    Mesh.export([doc.getObject("cuvette_holder")], os.path.join(OUT_STL, "cuvette_holder.stl"))
    pr = holder.copy()
    pr.rotate(V(0, 0, 0), V(1, 0, 0), 180.0)                                # the top face (Z = 0) on the bed
    pb = pr.BoundBox
    pr.translate(V(-(pb.XMin + pb.XMax) / 2.0, -(pb.YMin + pb.YMax) / 2.0, -pb.ZMin))
    o = doc.addObject("Part::Feature", "cuvette_holder_print")
    o.Shape = pr
    doc.recompute()
    path = os.path.join(OUT_STL, "print", "cuvette_holder_print.stl")
    Mesh.export([o], path)
    m = Mesh.Mesh(path)
    print("print copy %.1f x %.1f x %.1f mm, top face down; mesh solid=%s non-manifold=%s facets=%d" % (pb.XLength, pb.YLength, pb.ZLength, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.saveAs(os.path.join(HERE, "cuvette_holder.FCStd"))
    v = FreeCAD.newDocument("cuvette_holder_view")
    for name, shape in (("trough", trough), ("laser_flange_vendor_geometry", laser), ("camera_flange_vendor_geometry", camera), ("cuvette_holder", placed), ("cuvette_model", cuv)):
        v.addObject("Part::Feature", name).Shape = shape
    v.recompute()
    v.saveAs(os.path.join(HERE, "cuvette_holder_view.FCStd"))


main()
