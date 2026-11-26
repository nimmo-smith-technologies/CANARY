# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Laser housing cage (issue #21), version 5: one printed frame that bolts to the window flange (BR-102922-998) behind the collimator ring (collimator_v1.py) and carries the laser
driver board, the desiccant pack and the laser module; the fibre channel is cut into the frame itself (a groove round the wide top and bottom parts, ahead of the pack), and a separate clamp holds the board and
the frame's rear end together. The unit goes into the acrylic tube (bore radius 25.0); the rear flange follows once the link cable is on the driver board's J1.

Frame as collimator_v1.py: X is the optical axis, X = 0 at the flange's inner face (behind it is negative), M3 holes at (Y, Z) = (+-15.2, +-15.2), angles from +Y towards +Z (clockwise seen from behind).
The frame is printed with its front face (X = -4.4, against the collimator ring) on the bed, so the build direction is -X. A face that
points up the build direction... is not an issue; one that points down it and is steeper than 45 degrees from vertical is an overhang. The script lists their area by position.

Everything ends at X = -111, flush with the board's rear end; the board clamp (5 mm thick) sits behind that, inside the rear flange at about -118.7.

  ears, web     four ears (radius 4.2, X -8.4 to -4.4) on the M3 holes; a 4 mm web leads from the ears into the wide top part and the fins; a skin ring (radius 23.3 to 24.5) closes the front.
                One hole the size of the screw head (radius 3.7) runs back from each ear to the fibre ring, so that the screw heads and the hex key reach every screw from the rear before the fibre is coiled.
  top part      49.2 to 130.8 degrees (the edges of the desiccant tray's lips), radius 21.0 to 24.5, X -8.4 to the front of the pack (-43.5); it carries the channel. Over the pack tray there is nothing, so that the sachet lies directly against the tube bore.
                A stub (78 to 102 degrees, X -103 to -111) ends flat at the rear with an axial M3 hole and a nut slot (from below) for the board clamp.
  fins          two, Y +-7 to +-12.5, from the tube wall up to Z -17: the board rests on their tops at its two short ends only (2 mm steps; the seat between is recessed 2.2 mm for the pins that stand proud of its underside; the clamp's screw and nut sit in the free space under the board); wider (Y 2 to 16.5) from the front to X -43.5, then a loft into the fins. From X -92 back the fins' inner faces
                converge to a point and the fins are one block to the rear end, with an axial M3 hole and a nut slot (opening downwards) for the board clamp.
  board         its front end sits in a groove open to the sides (front block X -12 to -8.4), so it slides in along Y; its rear end is held by the clamp.
  board clamp   separate part (laser_board_clamp.stl), X -111 to -116: a plate behind the fins (one axial M3 screw into the joined fin ends) with a full ring round the wall up to the top strut's stub (a third screw), a 1.5 mm lip over the board's end strip (Y +-6, clear of the connectors) and two short arms along the board's long edges. The link cable's connector is unplugged to pass through the ring.
  rails, arms   two rails (6 mm wide, from 34 degrees off the top, X -111 to the wide top part; their front ends below the wide part tapered 1.1 : 1) hold the desiccant cage on a fin down each side in a 2.4 mm groove
                in each (open at the rear: the cage is drawn out backwards, through the board clamp's opening, once the rear flange is off; the wide top part stops it). At the rear the rails run on down the wall as arms (to 5 degrees
                above the horizontal, to X -63.4) that carry the bridge; each arm's end has a boss with a nut slot for a screw of the board clamp.
  module        on the axis (8 mm x 39 mm, X -66 to -105, centre Z 8), held by the bridge between the arms (part of the frame: a half groove above the module under a V-shaped web whose front faces slope 1.1 : 1 from the arms to a point over the module's centre line,
                so that it prints) and the lower half, a separate clamp (laser_clamp.stl) held by two M3 screws into nuts in slots in the bridge (open to the rear and the top).
  channel       a groove (floor radius 23.2, 1.3 deep, a vertical front wall at X -25.8, a rear wall that falls back 1.1 : 1 from the floor to the tube wall, X -37.7 at the floor) cut round the wide top part (49.2 to 130.8 degrees,
                radius 21 to 24.5, from the web to the pack tray) and round the bottom's wide part (the fins' wide part carried on to X -43.5, then tapering into the fins). The fibre is coiled into it before the frame goes into
                the tube, which closes it; the sides (about 0 and 180 degrees) are open.
  tray front    a cross rib (radius 18.5 to 21.5, the full width of the tray, front face sloping 1.1 : 1) joins the tray to the wide top part.

The board (Y +-14, Z -18.3 to -16.7, X -111 to -11) has its back unpopulated; component height up to 8 mm. Assembly: frame onto the flange (hex key from the rear), board in from the side, board clamp on,
pack in the tray, module and clamp, fibre coiled into the channel, frame into the tube.

Run:  flatpak run --filesystem=<repo> --env=CAGE_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD laser_cage.py
Writes laser_cage.FCStd (cage, clamps and the parts they are checked against) and the STLs in ../../exports/stl/housing-mounts/ (print copies in print/), and prints the checks.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("CAGE_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))
COLL_FILE = os.path.normpath(os.path.join(HERE, "..", "collimator", "collimator_v1.FCStd"))

R = 24.5                                   # the acrylic tube's bore is 25.0
LUG = 15.2
X0, XW = -4.4, -8.4                        # front face on the bed; the web's rear face
EAR_R, M3_CLEAR, HEAD_R = 4.2, 3.6, 3.7
TAPER_L = 15.0
REAR = -111.0                              # the frame ends here, flush with the board's rear end
CLAMP_X1 = -116.0                          # the board clamp, behind it
# fibre channel (arcs): front face, back face; the cavity is bounded by the rear flange (flat, 1.2 thick), the floor, and a front flange whose rear face slopes (1.1 : 1) so that it prints
CH_FF, CH_B = -26.0, -37.5
CH_RF = 1.2
CH_CAV = 7.6
FL_R0 = 23.2                               # the channel's floor: 1.3 mm below the cage's radius (the fibre is 0.9 mm: 0.4 mm to spare)
BOARD_X0, BOARD_X1, BOARD_HALF, BOARD_BOTTOM, BOARD_T, COMP_H = -111.0, -11.0, 14.0, -18.3, 1.6, 8.0     # the board's corners (Y +-14) are at radius 23.04: just inside the channel's floor
MOD_R, MOD_L, MOD_X1, MOD_Y, MOD_Z = 4.0, 39.0, -66.0, 0.0, 8.0
PACK = (54.0, 0.0, 0.0)                    # (the desiccant cage's length: desiccant_cage.py; it replaces the sachet of 58 x 31 x 8.5)
CAGE_FILE = os.path.join(HERE, "desiccant_cage.py")
RECESS_D = 2.2                             # under the board: its through-hole pins stand up to 1.75 mm proud and are clipped, so the seat is recessed by this (the pins' 1.75 and 0.45) between the 2 mm steps at its short ends
RECESS_HALF, RECESS_X1 = 17.5, -13.0       # the recess spans more than the fins' wide part (Y +-16.5), so that no strip is left beside the board, and stops 2 mm short of the board's front end (-11: its groove)
PACK_X1 = -43.5                            # the fibre channel's wide part (bottom fins) starts here
CAGE_X1 = -48.5                            # the desiccant cage's front face: the wide top part's rear face (5 mm further back than before, for more material at the joint with the rails and arms)
PACK_X0 = CAGE_X1 - PACK[0]
TRAY_A0, TRAY_A1 = 50.0, 130.0             # degrees: centred on the top strut (90)
PAD_X0 = -92.0                             # the fins' inner faces start to converge here
CH_TOP_A0, CH_TOP_A1, CH_R_IN = 49.2, 130.8, 21.0         # the wide top part (carries the channel): symmetrical about the top, as wide as the desiccant tray's lips (49.2 to 130.8); floor 1.3 mm thick under the channel
BC_Z = -22.2                               # the board clamp's screws: one into the joined fin ends (Y 0, Z BC_Z) and one into the end of each arm (at ARM_SCREW)
FIBRE_D, COIL_R, COIL_TURNS = 0.9, 23.7, 7
COIL_X = CH_FF - CH_RF - 0.5               # (approximately: the coil lies in the cavity)
GROOVE_R, NUT_AF, NUT_T = 3.9, 5.9, 2.8
CRADLE_TOP, CLAMP_L, SCREW_Y = 14.5, 8.0, 6.8           # the bridge between the arms (the module's upper clamp half, part of the frame): its top is 0.5 mm below the desiccant cage's lid; the lower half is laser_clamp
BR_XC, BR_YC, BR_YA, BR_YE = -81.5, 0.0, 18.5, 21.0                 # the bridge between the arms is part of the frame: a strip |Y| < 5 over the module (front face at X -81.5), the module's upper clamp half, with wings out to the arms whose front faces
CR_X0 = -92.5                                          # slope 1.1 : 1 (a V in plan) so that it prints: rear face X -92.5, the wings' fronts reach X CR_X1 at the arms. The module's centre is X -85.5
CR_X1 = BR_XC + 1.1 * (BR_YA - BR_YC)
CRADLE_XB = -89.5                                      # the lower clamp half, X -89.5 to -81.5, and its screws between
CRADLE_XM = CRADLE_XB + CLAMP_L / 2.0
# the rails hold the desiccant cage (a fin down each side in a groove in each rail); at the rear they run on down the wall as arms that carry the bridge
RAIL_FACE = 34.0                           # degrees from the centre line: the rails' inner faces (the cage's sides are at 32.5)
RAIL_W = 15.6                              # degrees: 6 mm at radius 22
ARM_A0, ARM_X1 = 0.0, -52.3          # the arms run down to 5 degrees above the horizontal, from the rear end to ARM_X1 (just ahead of the bridge)
FIN_R0, FIN_R1, FIN_PROUD = 21.4, 22.6, 1.8   # the cage's fins (desiccant_cage.py)
BOSS_R = 17.0                              # the arm-end bosses' inner radius (and the board clamp's tabs')
ARM_PHI, ARM_RH = 36.0, 20.6               # the board clamp's screw into each arm's end, 36 degrees up the arm, where the arm is thickened inwards (a boss) for a nut slot (the bridge is part of the frame, ahead of it)
ARM_SCREW = (ARM_RH * math.cos(math.radians(ARM_PHI)), ARM_RH * math.sin(math.radians(ARM_PHI)))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def wedge(x0, x1, a0, a1):
    n = max(2, int(abs(a1 - a0) / 15) + 2)
    pts = [V(x0, 0, 0)] + [V(x0, 60 * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))), 60 * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)] + [V(x0, 0, 0)]
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def sector(x0, x1, a0, a1, rin, rout=R):
    """x0 < x1."""
    return wedge(x0, x1, a0, a1).common(cyl_x(x0 - 1, x1 + 1, 0, 0, rout)).cut(cyl_x(x0 - 1, x1 + 1, 0, 0, rin))


DETENT_R, DETENT_H, DETENT_BEHIND = 1.2, 0.8, 1.5      # the rounded stop in each cage groove: sphere radius, how far it stands out of the groove's deep wall, and its distance behind the cage's rear fin end


def detent(x, a_face, side, gd):
    """A rounded stop (a sphere's cap, radius DETENT_R, standing DETENT_H out of the groove's deep wall) in the groove whose open face is at the angle a_face; the groove spans gd degrees from there into the rail,
    so its deep wall is at a_face + side * gd."""
    r_mid = (FIN_R0 + FIN_R1) / 2.0
    deep = a_face + side * gd
    ac = deep + side * math.degrees((DETENT_R - DETENT_H) / r_mid)                  # the sphere's centre lies inside the wall
    ball = Part.makeSphere(DETENT_R, V(x, r_mid * math.cos(math.radians(ac)), r_mid * math.sin(math.radians(ac))))
    lo, hi = sorted((a_face - side * 1.0, deep))
    return ball.common(sector(x - DETENT_R - 1.0, x + DETENT_R + 1.0, lo, hi, FIN_R0 - 0.2, FIN_R1 + 0.2))


def fuse_all(parts):
    return parts[0].fuse(parts[1:]).removeSplitter()


def loft(w0, w1):
    return Part.makeLoft([w0, w1], True, True)


def sector_wire(x, a0, a1, rin, rout=R, n=7):
    outer = [V(x, rout * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))), rout * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)]
    inner = [V(x, rin * math.cos(math.radians(a1 - (a1 - a0) * i / (n - 1))), rin * math.sin(math.radians(a1 - (a1 - a0) * i / (n - 1)))) for i in range(n)]
    pts = outer + inner
    return Part.makePolygon(pts + [pts[0]])


def fin_wire(x, y0, y1):
    """The fin's section at X = x for Y y0 < y1 (from the tube wall up to the board's lower face)."""
    zc = lambda y: -math.sqrt((R + 2.0) ** 2 - y * y)                          # a little outside the tube: the loft is then cut back to the true cylinder
    ym = 0.5 * (y0 + y1)
    pts = [V(x, y0, zc(y0)), V(x, ym, zc(ym)), V(x, y1, zc(y1)), V(x, y1, BOARD_BOTTOM), V(x, y0, BOARD_BOTTOM)]
    return Part.makePolygon(pts + [pts[0]])


def poly_xz(pts, y0, y1):
    """A prism over the polygon pts [(X, Z)], from Y y0 to y1."""
    w = Part.makePolygon([V(x, y0, z) for x, z in pts] + [V(pts[0][0], y0, pts[0][1])])
    return Part.Face(w).extrude(V(0, y1 - y0, 0))


def poly_xy(pts, z0, z1):
    """A prism over the polygon pts [(X, Y)], from Z z0 to z1."""
    w = Part.makePolygon([V(x, y, z0) for x, y in pts] + [V(pts[0][0], pts[0][1], z0)])
    return Part.Face(w).extrude(V(0, 0, z1 - z0))


def hexprism(x, y, z0, h):
    rc = NUT_AF / math.sqrt(3.0)
    pts = [V(x + rc * math.cos(math.radians(60 * i)), y + rc * math.sin(math.radians(60 * i)), z0) for i in range(6)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, 0, h))


def make_cage():
    parts = []
    for sy in (1, -1):                                                         # ears
        for sz in (1, -1):
            parts.append(cyl_x(XW, X0, sy * LUG, sz * LUG, EAR_R).common(cyl_x(XW - 1, X0 + 1, 0, 0, R)))
    parts.append(cyl_x(XW, X0, 0, 0, R).cut(cyl_x(XW - 1, X0 + 1, 0, 0, 23.3)))  # skin ring
    zhi = box(-200, 10, -40, 40, 7.0, 40)
    parts.append(sector(XW, X0, 40, 140, 20.0).common(zhi))                    # top web, lofted taper
    top_wide = sector(CAGE_X1, XW, CH_TOP_A0, CH_TOP_A1, CH_R_IN)             # the channel is cut into this: wide, symmetrical about the top, from the web to the pack tray
    parts.append(sector(XW, X0, 217, 323, 14.0).common(box(-200, 10, -40, 40, -40, -11.0)))   # bottom web, lofted tapers into the fins, fins joined at the rear
    fins = []
    for sy in (1, -1):
        y0, y1 = (7.0, 12.5) if sy > 0 else (-12.5, -7.0)
        ya, yb = (y0 - 5.0, y1 + 4.0) if sy > 0 else (y0 - 4.0, y1 + 5.0)
        fins.append(box(PACK_X1, XW, ya, yb, -30, BOARD_BOTTOM).common(cyl_x(PACK_X1 - 1, XW + 1, 0, 0, R)))      # the wide part: through the channel
        fins.append(loft(fin_wire(PACK_X1, ya, yb), fin_wire(PACK_X1 - TAPER_L, y0, y1)).common(cyl_x(PACK_X1 - 30, PACK_X1 + 1, 0, 0, R)))
        fins.append(box(PAD_X0, X0, y0, y1, -30, BOARD_BOTTOM).common(cyl_x(PAD_X0 - 1, X0 + 1, 0, 0, R)))
    xj = PAD_X0 - 7.0 * 1.1                                                            # the fins' inner faces converge on the centre-line from PAD_X0 to a single point (1.1 : 1, so that it prints); behind it the fins are one block
    fins.append(poly_xy([(PAD_X0 + 0.01, 12.5), (PAD_X0 + 0.01, 7.0), (xj, 0.0), (PAD_X0 + 0.01, -7.0), (PAD_X0 + 0.01, -12.5), (REAR, -12.5), (REAR, 12.5)], -30, BOARD_BOTTOM).common(cyl_x(REAR - 1, PAD_X0 + 1, 0, 0, R)))
    # the channel: floor at radius FL_R0, a vertical front wall, a rear wall that falls back 1.1 : 1 from the floor towards the tube wall (so that each layer grows outwards from the one before)
    nw = Part.makePolygon([V(x, r, 0) for x, r in ((CH_B - 0.2, FL_R0), (CH_B - 0.2 - (R + 1 - FL_R0) * 1.1, R + 1), (CH_FF + 0.2, R + 1), (CH_FF + 0.2, FL_R0), (CH_B - 0.2, FL_R0))])
    notch = Part.Face(nw).revolve(V(0, 0, 0), V(1, 0, 0), 360)
    parts.append(top_wide.cut(notch))
    parts.extend(f.cut(notch) for f in fins)
    # front block of the board's groove (the board slides in sideways; the clamp at the rear fixes it)
    front = box(-12.0, XW, -11.5, 11.5, -30, BOARD_BOTTOM + BOARD_T + 1.0).common(cyl_x(-13, XW + 1, 0, 0, R))
    parts.append(front.cut(box(-12.0, -11.0, -13, 13, BOARD_BOTTOM, BOARD_BOTTOM + BOARD_T + 0.2)))
    # rails along the desiccant cage's sides from the rear end to the wide top part, and arms that carry on down the wall at the rear (they carry the bridge over the module)
    a1 = 90.0 - RAIL_FACE
    RAIL_X1 = CAGE_X1 + 11.0                                                                               # the rails run 10 mm further forward, along the wide top part
    zr = 18.6                                                                                              # the rails' front ends: the part outside the wide top part (angles below 49.2) is tapered 1.1 : 1 so that it prints
    rtaper = [(RAIL_X1 - 1.1 * (zr - 12.0), 12.0), (RAIL_X1 + 2.0, 12.0), (RAIL_X1 + 2.0, zr), (RAIL_X1, zr)]
    for (a_lo, a_hi), (ylo, yhi) in (((a1 - RAIL_W, a1), (8.0, 26.0)), ((180.0 - a1, 180.0 - a1 + RAIL_W), (-26.0, -8.0))):
        parts.append(sector(REAR, RAIL_X1, a_lo, a_hi, 20.0).cut(poly_xz(rtaper, ylo, yhi)).cut(notch))
    # the arms' front ends are tapered 1.1 : 1 (from the rails' lower edge, Z 14.1, down to Z 0.5) so that each layer grows from the one before when the frame prints standing on its front face
    zt = 16.0
    taper_pts = [(ARM_X1 - 1.1 * (zt - 0.5), 0.5), (ARM_X1 + 1.0, 0.5), (ARM_X1 + 1.0, zt), (ARM_X1, zt)]
    # the arm ends' bosses (for the nut slots): thickened inwards, the front face sloping 1.1 : 1 (from the arm's inner radius at X REAR + 9 to radius 15 at REAR + 3.3) so that it prints
    bw = Part.makePolygon([V(x, r, 0) for x, r in ((REAR, BOSS_R), (REAR + 3.3, BOSS_R), (REAR + 9.0, 20.2), (REAR, 20.2), (REAR, BOSS_R))])
    brev = Part.Face(bw).revolve(V(0, 0, 0), V(1, 0, 0), 360)
    parts.append(brev.common(wedge(REAR - 1.0, REAR + 10.0, ARM_PHI - 9.0, ARM_PHI + 9.0)))
    parts.append(brev.common(wedge(REAR - 1.0, REAR + 10.0, 180.0 - ARM_PHI - 9.0, 180.0 - ARM_PHI + 9.0)))
    for arm, (ylo, yhi) in ((sector(REAR, ARM_X1, ARM_A0, a1, 20.0), (8.0, 26.0)), (sector(REAR, ARM_X1, 180.0 - a1, 180.0 - ARM_A0, 20.0), (-26.0, -8.0))):
        parts.append(arm.cut(poly_xz(taper_pts, ylo, yhi)).cut(box(REAR - 1.0, ARM_X1 + 1.0, ylo, yhi, -5.0, MOD_Z)))      # the arms' lower face is the plane of the bridge's underside (Z 8)
    # the bridge over the module, part of the frame
    apex = [(BR_XC, BR_YC)] if BR_YC <= 0.0 else [(BR_XC, BR_YC), (BR_XC, -BR_YC)]                          # the V comes to a point over the module's centre line (nothing is left to bridge)
    bridge = poly_xy([(CR_X0, -BR_YE), (CR_X0, BR_YE), (CR_X1, BR_YE), (CR_X1, BR_YA)] + apex + [(CR_X1, -BR_YA), (CR_X1, -BR_YE)], MOD_Z, CRADLE_TOP).common(cyl_x(CR_X0 - 1.0, CR_X1 + 1.0, 0, 0, 20.5))
    parts.append(bridge)
    cage = fuse_all(parts)
    cage = cage.cut(cyl_x(REAR - 0.1, REAR + 8.0, 0.0, BC_Z, M3_CLEAR / 2.0))   # the board clamp's screw into the joined fin ends: the nut slot opens downwards (the nut is loaded before the cage goes into the tube)
    cage = cage.cut(box(REAR + 3.2, REAR + 3.2 + NUT_T, -2.95, 2.95, -40.0, BC_Z + 2.95))
    # the desiccant cage's fin grooves in the rails' inner faces (the whole length, open at the rear: the cage is drawn out backwards; they end at the wide top part, which stops it)
    gd = math.degrees((FIN_PROUD + 0.6) / 22.0)
    cage = cage.cut(sector(REAR - 1.0, CAGE_X1, a1 - gd, a1 + 1.0, FIN_R0 - 0.2, FIN_R1 + 0.2))
    cage = cage.cut(sector(REAR - 1.0, CAGE_X1, 180.0 - a1 - 1.0, 180.0 - a1 + gd, FIN_R0 - 0.2, FIN_R1 + 0.2))
    # a rounded stop in each groove, just behind the cage's rear fin end when it is in (the cage is pushed in from the rear): the fins click over it
    cage = cage.fuse(detent(PACK_X0 - DETENT_BEHIND, a1, -1, gd)).fuse(detent(PACK_X0 - DETENT_BEHIND, 180.0 - a1, 1, gd)).removeSplitter()
    # the module's half groove in the bridge, and the nut slots and screw holes for the lower clamp half (the slots open to the rear and the top; the cage above holds the nuts in)
    cage = cage.cut(cyl_x(CR_X0 - 1.0, CR_X1 + 1.0, MOD_Y, MOD_Z, GROOVE_R))
    for sy in (1, -1):
        cage = cage.cut(Part.makeCylinder(M3_CLEAR / 2.0, 14.0, V(CRADLE_XM, sy * SCREW_Y, MOD_Z - 0.1), V(0, 0, 1)))
        cage = cage.cut(box(CR_X0 - 1.0, CRADLE_XM + 3.1, sy * SCREW_Y - 2.95, sy * SCREW_Y + 2.95, CRADLE_TOP - NUT_T - 0.4, CRADLE_TOP + 0.1))
    # the screw holes and nut slots at the arm ends (for the board clamp)
    for sy in (1, -1):
        cage = cage.cut(cyl_x(REAR - 0.1, REAR + 9.0, sy * ARM_SCREW[0], ARM_SCREW[1], M3_CLEAR / 2.0))
        slot = box(REAR + 3.2, REAR + 3.2 + NUT_T + 0.4, ARM_RH - 6.0, ARM_RH + 3.3, -3.25, 3.25)       # the nut slot: open inwards, along the radius (a nut loads from the axis side), 6.5 mm wide (the boss is 6 mm across there), so no thin side walls are left
        slot.rotate(V(0, 0, 0), V(1, 0, 0), ARM_PHI if sy > 0 else 180.0 - ARM_PHI)
        cage = cage.cut(slot)
    for sy in (1, -1):                                                     # the flange screws: one hole the size of the head and its driver clearance, from the ear back to the fibre ring
        for sz in (1, -1):
            y, z = sy * LUG, sz * LUG
            hx = XW - TAPER_L + HEAD_R * 1.1                                       # the clearance hole ends where the tapers land; its end is a 1.1 : 1 cone so that it prints
            cage = cage.cut(cyl_x(XW - 0.1, X0 + 0.1, y, z, M3_CLEAR / 2.0)).cut(cyl_x(hx, XW + 0.01, y, z, HEAD_R)).cut(Part.makeCone(HEAD_R, 0.05, HEAD_R * 1.1, V(hx, y, z), V(-1, 0, 0)))
    # the recess under the board (the board rests on 2 mm steps at its two short ends); the steps' front faces slope 1.1 : 1 (down towards the front) so that the frame prints standing on its front face (building towards -X)
    sl = RECESS_D * 1.1
    void = poly_xz([(REAR + 2.0, BOARD_BOTTOM), (REAR + 2.0 + sl, BOARD_BOTTOM - RECESS_D), (RECESS_X1, BOARD_BOTTOM - RECESS_D), (RECESS_X1, BOARD_BOTTOM)], -RECESS_HALF, RECESS_HALF)
    cage = cage.cut(void)
    return cage.removeSplitter()


def make_clamp():
    """Lower half of the module clamp, under the frame's bridge: two M3 screws (counterbored from below) into the bridge's nuts (the slots open to the rear and the top; the desiccant cage above holds the nuts in)."""
    c = box(CRADLE_XB, CRADLE_XB + CLAMP_L, -9.0, 9.0, MOD_Z - 5.1, MOD_Z)
    c = c.cut(cyl_x(CRADLE_XB - 1, CRADLE_XB + CLAMP_L + 1, MOD_Y, MOD_Z, GROOVE_R))
    for sy in (1, -1):
        c = c.cut(Part.makeCylinder(M3_CLEAR / 2.0, 6.0, V(CRADLE_XM, sy * SCREW_Y, MOD_Z - 5.2), V(0, 0, 1)))
        c = c.cut(Part.makeCylinder(3.2, 2.3, V(CRADLE_XM, sy * SCREW_Y, MOD_Z - 5.2), V(0, 0, 1)))
    return c


def make_board_clamp():
    """Behind the board and the frame's flat ends: a plate across the fins (one axial M3 screw), a C-shaped ring with its top open (the desiccant cage is drawn out backwards through the opening), a tab at each side
    with a screw into the end of each arm, a lip over the board's end strip and two short arms along its long edges."""
    inside = cyl_x(CLAMP_X1 - 1, REAR + 1, 0, 0, 24.4)
    c = box(CLAMP_X1, REAR, -25.0, 25.0, -30.0, BOARD_BOTTOM + 3.5).common(inside)   # the plate runs out to the ring on both sides
    c = c.fuse(cyl_x(CLAMP_X1, REAR, 0, 0, 24.4).cut(cyl_x(CLAMP_X1 - 1, REAR + 1, 0, 0, 21.6)))      # a full ring: the link cable's connector is unplugged to pass through it
    c = c.cut(sector(CLAMP_X1 - 1.0, REAR + 1.0, 46.0, 134.0, 21.0, 25.0))                                   # the opening for the desiccant cage (the fin tips at 39.4 from the centre line, 50.6 and 129.4); it ends where the tabs do (46 and 134), so no horn of the ring stands beside it
    for a_lo, a_hi in ((ARM_A0, 46.0), (134.0, 180.0 - ARM_A0)):
        c = c.fuse(sector(CLAMP_X1, REAR, a_lo, a_hi, BOSS_R, 24.4).cut(box(CLAMP_X1 - 1.0, REAR + 1.0, -30.0, 30.0, -30.0, MOD_Z)))      # tabs: the lower edge is the same plane as the arms' (Z 8), the inner radius the bosses'                                          # a tab each side (no slots), with the screw hole low on it
    c = c.fuse(box(REAR, REAR + 1.5, -6.0, 6.0, BOARD_BOTTOM + BOARD_T + 0.2, BOARD_BOTTOM + 3.5))
    for sy in (1, -1):
        y0, y1 = (14.1, 15.4) if sy > 0 else (-15.4, -14.1)
        c = c.fuse(box(REAR, REAR + 6.0, y0, y1, BOARD_BOTTOM, BOARD_BOTTOM + 3.0))
    c = c.cut(cyl_x(CLAMP_X1 - 0.1, REAR + 0.1, 0.0, BC_Z, M3_CLEAR / 2.0))
    c = c.cut(cyl_x(CLAMP_X1 - 0.1, CLAMP_X1 + 2.5, 0.0, BC_Z, 3.2))
    for sy in (1, -1):
        c = c.cut(cyl_x(CLAMP_X1 - 0.1, REAR + 0.1, sy * ARM_SCREW[0], ARM_SCREW[1], M3_CLEAR / 2.0))
        c = c.cut(cyl_x(CLAMP_X1 - 0.1, CLAMP_X1 + 2.5, sy * ARM_SCREW[0], ARM_SCREW[1], 3.2))            # counterbored like the lower screw
    return c.removeSplitter()


def make_board():
    return box(BOARD_X0, BOARD_X1, -BOARD_HALF, BOARD_HALF, BOARD_BOTTOM, BOARD_BOTTOM + BOARD_T)


def make_components():
    return box(BOARD_X0, BOARD_X1, -BOARD_HALF, BOARD_HALF, BOARD_BOTTOM + BOARD_T, BOARD_BOTTOM + BOARD_T + COMP_H)


def make_module():
    return cyl_x(MOD_X1 - MOD_L, MOD_X1, MOD_Y, MOD_Z, MOD_R)


def make_connector():
    return cyl_x(-61.6, -39.6, 0, 0, 4.3)


def make_pack():
    """The desiccant cage (desiccant_cage.py: base and lid, fused), its band centred on the top (90 degrees), turned end for end: end B (with the extraction eye) at the rear, end A at the front, spanning PACK_X0 to PACK_X0 + 54."""
    base, lid = make_desiccant_cage()
    return base.fuse(lid)


def make_desiccant_cage():
    src = open(CAGE_FILE).read().rsplit("\nmain()", 1)[0] + "\n"
    g = {"__name__": "cage"}
    os.environ["MNT_DIR"] = os.path.dirname(CAGE_FILE)
    exec(compile(src, "desiccant_cage.py", "exec"), g)
    def turned(sh):                                                                  # turned end for end about the vertical, so that end B (the extraction eye) is at the rear
        t = g["place"](sh, 90.0, PACK_X0)
        t.rotate(V(PACK_X0 + g["L"] / 2.0, 0, 0), V(0, 0, 1), 180.0)
        return t
    return turned(g["make_base"]()), turned(g["make_lid"]())


def make_coil():
    out = None
    for i in range(COIL_TURNS):
        t = Part.makeTorus(COIL_R, FIBRE_D / 2.0, V(CH_B + CH_RF + 1.0 + i * FIBRE_D, 0, 0), V(1, 0, 0))
        out = t if out is None else out.fuse(t)
    return out


def load_collimator():
    doc = FreeCAD.openDocument(COLL_FILE)
    shapes = {o.Name: o.Shape.copy() for o in doc.Objects if o.TypeId == "Part::Feature" and not o.Name.endswith("_print")}
    FreeCAD.closeDocument(doc.Name)
    return shapes


def overhangs(path, bed_x, direction):
    """Area of facets that face down the build direction and are steeper than 45 degrees from vertical, not on the bed, in 10 mm bins of X.
    direction -1: built in -X (the frame, bed at bed_x); +1: built in +X (the arcs)."""
    m = Mesh.Mesh(path)
    bins, total = {}, 0.0
    for f in m.Facets:
        nx = f.Normal.x * (-direction)
        if nx > 0.707 and ((direction < 0 and max(p[0] for p in f.Points) < bed_x - 0.05) or (direction > 0 and min(p[0] for p in f.Points) > bed_x + 0.05)):
            total += f.Area
            k = int(min(p[0] for p in f.Points) // 10) * 10
            bins[k] = bins.get(k, 0.0) + f.Area
    return total, bins


def overhang_clusters(path, bed_x, direction, top=10):
    m = Mesh.Mesh(path)
    cl = {}
    for f in m.Facets:
        nx = f.Normal.x * (-direction)
        if nx > 0.707 and ((direction < 0 and max(p[0] for p in f.Points) < bed_x - 0.05) or (direction > 0 and min(p[0] for p in f.Points) > bed_x + 0.05)):
            c = [sum(p[i] for p in f.Points) / 3.0 for i in range(3)]
            k = (round(c[0] / 6.0) * 6, round(c[1] / 6.0) * 6, round(c[2] / 6.0) * 6)
            cl[k] = cl.get(k, 0.0) + f.Area
    return sorted(cl.items(), key=lambda kv: -kv[1])[:top]


def bins_text(bins):
    return ", ".join("%d: %.0f" % (k, v) for k, v in sorted(bins.items(), reverse=True))


def print_copy(shape, up_axis_sign):
    """Rotate so that the X axis points down (up_axis_sign -1: build in -X, the front on the bed) or up (+1: build in +X, the back on the bed), and put it on the bed."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(0, 1, 0), 90.0 if up_axis_sign < 0 else -90.0)
    b = s.BoundBox
    s.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    return s


def main():
    cage = make_cage()
    assert cage.isValid() and cage.Volume > 0
    bb = cage.BoundBox
    print("cage volume %.0f mm3 (%.1f g at 1.3 g/cm3)  solids %d  X %.1f to %.1f  max radius %.2f" % (cage.Volume, cage.Volume / 1000.0 * 1.3, len(cage.Solids), bb.XMin, bb.XMax, max(math.hypot(v.Point.y, v.Point.z) for v in cage.Vertexes)))
    others = {"board": make_board(), "components 8 mm": make_components(), "module": make_module(), "connector": make_connector(), "desiccant cage": make_pack(), "fibre coil": make_coil()}
    for name, s in load_collimator().items():
        others["collimator " + name] = s
    for name, s in others.items():
        print("overlap cage / %-26s %8.3f mm3" % (name, cage.common(s).Volume))
    print("desiccant cage (X %.1f to %.1f): closest to the frame %.2f mm; to the module %.2f mm; to the tube wall (radius 25.0) %.2f mm; lateral play in the tray's lips %.1f mm each side" % (
        PACK_X0, CAGE_X1, cage.distToShape(others["desiccant cage"])[0], others["module"].distToShape(others["desiccant cage"])[0], 25.0 - max(math.hypot(v.Point.y, v.Point.z) for v in others["desiccant cage"].Vertexes),
        (math.radians(TRAY_A0 + 0.8 - 57.0) * 22.0) * -1.0))
    sl = RECESS_D * 1.1
    zone = box(REAR + 2.0 + sl, RECESS_X1, -14.0, 14.0, BOARD_BOTTOM - 1.75, BOARD_BOTTOM)
    print("board seat: frame material inside the 1.75 mm pin zone under the board (X %.1f to %.1f, Y +-14): %.3f mm3 (0 = clear)" % (REAR + 2.0 + sl, RECESS_X1, cage.common(zone).Volume))
    for name, sh in load_collimator().items():
        print("overlap components 8 mm / collimator %-12s %8.3f mm3; nearest distance %.2f mm" % (name, others["components 8 mm"].common(sh).Volume, others["components 8 mm"].distToShape(sh)[0]))
    for sy in (1, -1):
        for sz in (1, -1):
            print("screw line (%+d, %+d), the head and a hex key from X -10 to -23.4 (the clearance hole's end), blocked by %.3f mm3" % (sy, sz, cage.common(cyl_x(-23.4, -10.0, sy * LUG, sz * LUG, 1.25)).Volume))
    bclamp = make_board_clamp()
    print("board clamp overlap: cage %.3f, board %.3f, components envelope %.3f (the lip over the board's end strip), module %.3f mm3" % (cage.common(bclamp).Volume, bclamp.common(others["board"]).Volume, bclamp.common(others["components 8 mm"]).Volume, bclamp.common(others["module"]).Volume))
    mclamp = make_clamp()
    horn = sum(bclamp.common(sector(CLAMP_X1 - 1.0, REAR + 1.0, lo, hi, 21.6, 24.4)).Volume for lo, hi in ((46.0, 48.8), (131.2, 134.0)))
    print("board clamp: ring material beside the opening, between the tabs' ends and the old opening edges (46 to 48.8 and 131.2 to 134 degrees): %.3f mm3 (0 = no horn)" % horn)
    print("FRAME: valid %s, solids %d" % (cage.isValid(), len(cage.Solids)))
    dc, bcl = others["desiccant cage"], make_board_clamp()
    def moved(sh, dx=0.0, dz=0.0):
        t = sh.copy()
        t.translate(V(dx, 0, dz))
        return t
    # the cage is drawn out backwards; the module and the lower clamp half go in from below
    cage_path = max(cage.common(moved(dc, -dx)).Volume + bcl.common(moved(dc, -dx)).Volume + others["module"].common(moved(dc, -dx)).Volume for dx in (5.0, 15.0, 30.0, 45.0, 60.0, 80.0))
    mclamp_ = make_clamp()
    from_below = max(cage.common(moved(others["module"], 0, -dz)).Volume + cage.common(moved(mclamp_, 0, -dz)).Volume for dz in (2.0, 6.0, 10.0, 14.0, 20.0))
    print("PATHS: the desiccant cage drawn out backwards (5 to 80 mm): overlap with the frame, board clamp and module %.3f mm3 (0 = clear); the module and the lower clamp half brought up from below (2 to 20 mm): overlap with the frame %.3f mm3" % (cage_path, from_below))
    print("bridge (part of the frame): top at Z %.1f, the cage's lowest point at Z %.1f (%.2f mm clear); the module's groove (radius %.1f) closes onto the module: overlap of the frame with the module %.2f mm3; central strip |Y| < %.1f at X %.1f to %.1f, wings out to X %.1f at the arms" % (
        CRADLE_TOP, min(v.Point.z for v in dc.Vertexes), min(v.Point.z for v in dc.Vertexes) - CRADLE_TOP, GROOVE_R, cage.common(others["module"]).Volume, BR_YC, CR_X0, BR_XC, CR_X1))
    print("desiccant cage: %.2f mm to the wall (radius 25.0); touching the frame only at its front end (distance to the frame %.2f); thicker than the old sachet band: flat face at Z %.1f" % (
        25.0 - max(math.hypot(v.Point.y, v.Point.z) for v in dc.Vertexes), dc.distToShape(cage)[0], min(v.Point.z for v in dc.Vertexes)))
    print("module clamp overlap with the cage %.3f, with the module %.3f mm3 (closes onto it by design: groove radius %.1f)" % (cage.common(mclamp).Volume, mclamp.common(others["module"]).Volume, GROOVE_R))
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("laser_cage")

    def add(name, shape, stl=None, print_stl=None, up=-1):
        o = doc.addObject("Part::Feature", name)
        o.Shape = shape
        if stl:
            Mesh.export([o], os.path.join(OUT_STL, stl))
        if print_stl:
            p = doc.addObject("Part::Feature", name + "_print")
            p.Shape = print_copy(shape, up)
            Mesh.export([p], os.path.join(OUT_STL, "print", print_stl))
        return o
    add("laser_cage", cage, "laser_cage.stl", "laser_cage_print.stl", -1)
    t, b = overhangs(os.path.join(OUT_STL, "laser_cage.stl"), X0, -1)
    print("cage overhang area %.0f mm2; by X (10 mm bins): %s" % (t, bins_text(b)))
    print("largest overhang clusters (X, Y, Z in 6 mm cells: mm2): " + "; ".join("(%d,%d,%d): %.0f" % (k[0], k[1], k[2], v) for k, v in overhang_clusters(os.path.join(OUT_STL, "laser_cage.stl"), X0, -1)))
    add("laser_clamp", mclamp, "laser_clamp.stl", "laser_module_clamp_print.stl", +1)         # rear face on the bed
    add("board_clamp", bclamp, "laser_board_clamp.stl", "laser_board_clamp_print.stl", +1)   # rear face on the bed
    for name, s in others.items():
        add(name.replace(" ", "_"), s)
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "laser_cage.FCStd"))


main()
