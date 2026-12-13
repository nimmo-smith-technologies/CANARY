# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Camera-housing mount, version 0 (issue #21): one printed frame that screws to the two UPPER M3 holes of the rear bulkhead flange (BR-102922-004) and carries the camera-housing PCB (with the
PocketBeagle 2 on top, LEDs up), the battery and the desiccant cage (desiccant_cage.py, the same cage as the laser frame's). The receiver coil is held by its own clip (../dock/rx_coil_clip.py) on the two lower holes. The housing is assembled rear bulkhead
first: the mount is screwed on, the coil clip is screwed on, the desiccant cage, the battery, the PCB and the PB2 go in from the open camera end, the camera connector is plugged in, and the front (window) flange follows.

Frame as the coil clip: X is the housing's axis, 0 at the bulkhead flange's inner face and positive towards the window flange (the camera cage's ring stands 3 mm inside the window flange, and 0.5 mm clear of the screw heads that hold the camera in the window flange, so the mount's usable
length is 115.2 mm: the window flange's inner face is 118.7 mm from the bulkhead's); Y is horizontal (along the flange lugs); Z is up. Angles run from +Y towards +Z. Everything the frame touches is the tube bore (radius 25.0;
the frame is made to radius 24.5).

  end plate   X 0 to 4.2: a ring sector (radius 20.0 to 24.5, -27 to 213 degrees: open at the bottom, where the coil clip's feet and the penetrators are) with two ears (X 0 to 2.8) at the upper M3 holes
              (+-15.2, +15.2), and one hole the size of the screw head from each ear to X 14.3 so that the heads and a hex key reach the screws from the camera end.
  skids       two ring sectors of the same radii (-27 to 22 degrees on each side; the cradle's ledges, down to -56 degrees, start at X 33 and overlap the coil clip's end), X 0 to 114.3, riding the bore. Everything is cut from them:
              the PCB's rebate (the PCB is lowered in between the camera-end lips; two board stops at its camera end, chamfered, cam it 0.2 mm towards the bulkhead against the rebate's end wall), the battery's pocket (its sides rest on the skids
              and the ledges; the steps at the pocket's ends are its stops), the reed switch's clearance, and a pocket and a cable channel in the skids' inner faces for each of the plugs of J4, J6 and J2 (they mate from below; the cables run straight down).
  nothing else: the PCB, the PB2, the battery and the cage tie the two skids together once they are in. (A tie between the skids anywhere but at the end plate prints as a bridge; the mount is printed with its
  X = 0 face on the bed.)

Layout (Z from the housing's axis; the stack is set from the battery, which is below the RTC module's underside parts):
  PCB      100 x 45 x 1.6, X 13.5 to 113.5 (the connectors J4 to J6 at its bulkhead end), underside at Z +5.2.
  PB2      on its top face, X 22.1 to 77.1, 35 wide, its top 11.0 above the PCB's top over the central 15 mm of its width and 8.9 at the edges (measured); the LEDs face up.
  dongle   WiFi dongle and its OTG shim beyond the PB2's USB-C port.
  battery  62 x 38.5 x 8.5, X 42 to 104, top 0.5 mm below the RTC module's underside, bottom at Z -12.3.
  cage     the desiccant cage, 54 long, X 52.5 to 106.5, on the bore below the battery between the ledges' ends (flat face 15.0 below the axis, 65 degrees wide): it slides in and out from the camera end on a fin down each side
           in grooves in the ledges (the grooves stop at X 52.0), and the camera cage's ring (X 115.2) keeps it in. Its flat lid faces the battery, its vented outer plate the tube wall.
  Rx board the 25 x 15 receiver driver board: placed as an envelope only (its holder is still to design).

Run:  flatpak run --filesystem=<repo> --env=MNT_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD camera_housing_mount.py
Writes camera_housing_mount.FCStd and camera_housing_mount.stl (and print/camera_housing_mount_print.stl: X = 0 face on the bed) into ../../exports/stl/housing-mounts/, and prints the fit checks.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("MNT_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "housing-mounts"))
CLIP_FILE = os.path.normpath(os.path.join(HERE, "..", "dock", "rx_coil_clip.py"))
CAGE_FILE = os.path.join(HERE, "desiccant_cage.py")

R = 24.5                                   # the frame's outer radius (the bore is 25.0)
R_IN = 20.0
HOLE = 15.2                                # the flange's M3 holes at (+-15.2, +-15.2)
M3_CLEAR, HEAD_R = 3.6, 3.7
PLATE_T, EAR_T, EAR_R = 4.2, 2.8, 4.2
EXT_X0 = 33.0                              # the cradle's ledges start here and grow downwards at 1.05 : 1: they overlap the coil clip's end (X 50) by more than 1 mm, which links the clip to the body
LIP_L = 3.0                                # the camera-end lips: 3 mm long, overlapping the PCB's corners by 2 mm
LIP_TIP = 20.5
STOP_INT = 0.2                             # the board stop's interference with the PCB's nominal end
USABLE = 115.2                             # window flange's inner face (118.7) less the camera cage's ring (3) and 0.5 mm for the screw heads that hold the camera in the window flange
SKID_END = 114.3                           # the skids run to just short of the camera cage's ring (115.2): they carry the PCB's camera-end corners
SKID_A0, SKID_A1 = -27.0, 22.0             # up to X = BAT_X0 on each side; the battery's cradle goes lower
CRADLE_A0 = -56.0
# PCB (camera-pcb/canary-camera-pcb.kicad_pcb): outline 100 x 45, PCB x 50 to 150 is mount X 6 to 106
PCB_X0, PCB_L, PCB_W, PCB_T = 13.5, 100.0, 45.0, 1.6      # the PCB ends 0.8 mm short of the skids' end: as close to the camera as it goes (the frame is 0.5 mm shorter: the PCB moved with the camera end)
PCB_BOT = 5.2                              # 1 mm higher than version 0, for the battery and the cage below it
ZSH = PCB_BOT - 4.2                        # the shift of every level that is set from the PCB
PCB_TOP = PCB_BOT + PCB_T
PB2_H, PB2_EDGE_H, PB2_CENTRE_W = 11.0, 8.9, 15.0      # PB2's top above the PCB's top face (measured): 11.0 over the central 15 mm of its width, 8.9 at the edges
PB2_X0, PB2_L, PB2_W = PCB_X0 + 8.6, 55.0, 35.0
GROOVE_CLEAR = 0.2
RTC_X0, RTC_X1, RTC_Y = PCB_X0 + 63.8, PCB_X0 + 85.2, 11.5   # underside, 8.5 mm tall; its Y half-extent about the PCB's centre line
BAT_L, BAT_W, BAT_T = 62.0, 38.5, 8.5
BAT_X0 = 42.0                              # the battery's end is behind the camera connector J3 (X 105.7 to 111.2): its plug mates from below
BAT_END = BAT_X0 + BAT_L
BAT_TOP = PCB_BOT - 8.5 - 0.5              # 0.5 mm below the RTC module's parts
BAT_BOT = BAT_TOP - BAT_T
BAT_CLEAR = 0.3
PLUG_H = 7.5                               # a plug's depth below the PCB's underside (the receptacle's 6 mm and the plug's crimp end)
REED = (PCB_X0 + 38.8, PCB_X0 + 61.2, 18.6, 22.4, PCB_TOP + 2.4)       # X0, X1, Y0, Y1 (the +Y side) and the top Z of the reed switch on the PCB's top face
CAGE_X0 = 52.5                             # the desiccant cage (desiccant_cage.py, 54 long) lies on the bore below the battery, between the ledges, on its fins in a groove in each; the coil clip ends at X 50.4 and the camera cage's ring stands at 115.2
FIN_R0, FIN_R1, FIN_PROUD = 21.4, 22.6, 1.8      # the cage's fins (desiccant_cage.py)
GROOVE_X0 = CAGE_X0 - 0.5                  # the ledges' grooves for them stop here
TIE_W, TIE_RECESS = 3.0, 1.5               # the battery's cable tie: slot and recess width, recess depth
TIE_UP, TIE_LOW = (-9.2, -7.6), (-15.4, -13.8)    # the Z ranges of the upper slot (midway up the battery pocket's side face, Z -12.6 to -4.2) and of the one below the shelf
TIE_A0, TIE_A1 = -37.5, -18.5                   # the recess between them on the outside: the angles of the frame's perimeter (the right side; the left is its mirror)
BAT_CHAMFER = 0.75                         # the fill in the corner between the shelf and the pocket's side wall
POCKET_DEEPER = 1.0                        # the plug pockets' floors are this much lower (clearance to the connectors, from the trial fit)
POCKET_FAR_EXTRA = {"J4 laser": 2.5, "J6 Celsius": 2.5}   # the pockets' far walls (towards the camera) moved this far on, to aid assembly
NO_CHANNEL = ("J6 Celsius",)                # no cable channel for these plugs (the wires are flexible enough)
NEAR_EXTRA = {"J2 receiver": 5.0}          # the pocket's and the channel's walls towards the bulkhead moved this far on: plenty of room for a 3-pin plug (2 mm wider than the 2-pin one)
PLUG_GROW = {"J2 receiver": 2.0}           # the 3-pin plug's extra width towards the bulkhead, for the checks
LIP_GROW = 1.0                             # the camera-end lips grow by this, diagonally from the PCB's corners (the lip's diagonal edge is moved in 1 mm)
DETENT_R, DETENT_H, DETENT_AHEAD = 1.2, 0.8, 1.5     # the rounded stop in each cage groove: sphere radius, how far it stands out of the groove's deep wall, and its distance behind the cage's rear fin end
NOTCH_R = 23.1                             # the plug notches cut the skids' inner faces out to this radius (the frame is 24.5)
RX_X0, RX_X1, RX_FLAT_Z = 12.0, 37.0, -18.0   # the Rx driver board (25 x 15 x 4) lies on a flat (Z = RX_FLAT_Z) inside the coil clip's shell, over the coil
DONGLE = (PB2_X0 + 55.0, PB2_X0 + 85.4, 8.0, PCB_TOP + 7.7, PCB_TOP + 15.2)    # X0, X1, half width, Z0, Z1


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, r):
    return Part.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def wedge(x0, x1, a0, a1):
    n = max(2, int(abs(a1 - a0) / 15) + 2)
    pts = [V(x0, 0, 0)] + [V(x0, 60 * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))), 60 * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)] + [V(x0, 0, 0)]
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))


def sector(x0, x1, a0, a1, rin, rout=R):
    return wedge(x0, x1, a0, a1).common(cyl_x(x0 - 1, x1 + 1, 0, 0, rout)).cut(cyl_x(x0 - 1, x1 + 1, 0, 0, rin))


def fuse_all(parts):
    return parts[0].fuse(parts[1:]).removeSplitter()


def poly_xy(pts, z0, z1):
    w = Part.makePolygon([V(x, y, z0) for x, y in pts] + [V(pts[0][0], pts[0][1], z0)])
    return Part.Face(w).extrude(V(0, 0, z1 - z0))


def mirror_angle(a):
    return 180.0 - a


def rx_envelope(grow=0.0):
    """The Rx driver board (25 x 15 x 4) on the flat inside the clip's shell."""
    return box(RX_X0 - grow, RX_X1 + grow, -7.5 - grow, 7.5 + grow, RX_FLAT_Z - grow, RX_FLAT_Z + 4.0 + grow)


def clip_shell():
    src = open(CLIP_FILE).read().rsplit("\nmain()", 1)[0] + "\n"
    g = {"__name__": "clip"}
    os.environ["DOCK_DIR"] = os.path.dirname(CLIP_FILE)
    exec(compile(src, "rx_coil_clip.py", "exec"), g)
    clip_shell.head_slot = g["head_slot"]
    return g["make_clip"]()


def foot_web(sy, length=9.0):
    """A web of the width of the clip's pad (8 mm) from the lower screw hole (sy * 15.2, -15.2) tangentially towards the end plate, X 0 to 5 (the head slot is cut through it afterwards), within radius 20 to 24.5."""
    c = (sy * HOLE, -HOLE)
    r = math.hypot(*c)
    nr = (c[0] / r, c[1] / r)
    th = math.atan2(c[1], c[0])
    t = (-math.sin(th), math.cos(th))
    if sy < 0:
        t = (-t[0], -t[1])                          # towards the plate's lower edge (decreasing angle on this side)
    w = 4.0
    pts = [(c[0] + w * nr[0], c[1] + w * nr[1]), (c[0] - w * nr[0], c[1] - w * nr[1]),
           (c[0] - w * nr[0] + length * t[0], c[1] - w * nr[1] + length * t[1]), (c[0] + w * nr[0] + length * t[0], c[1] + w * nr[1] + length * t[1])]
    web = poly_yz(pts).extrude(V(5.0, 0, 0))
    ring = cyl_x(0.0, 5.0, 0, 0, R).cut(cyl_x(-1.0, 6.0, 0, 0, R_IN))
    return web.common(ring)


def make_ledge(side):
    """One side's cradle ledge: radius 20 to 24.5, from -56 up to 22 degrees, starting at EXT_X0 with its lower boundary at the skid's lower edge and falling 1.05 : 1 as X grows."""
    b0, b1 = (CRADLE_A0, SKID_A1) if side > 0 else (180.0 - SKID_A1, 180.0 - CRADLE_A0)
    zlo = R_IN * math.sin(math.radians(SKID_A0)) - 0.02                # the skid's lowest inner edge: the ledge starts inside the skid's own section, so there is no start face
    keep = Part.Face(Part.makePolygon([V(x, 0, z) for x, z in ((EXT_X0, zlo), (EXT_X0 + (zlo + 25.0) * 1.05, -25.0), (SKID_END + 1, -25.0), (SKID_END + 1, 12.0), (EXT_X0, 12.0), (EXT_X0, zlo))])).extrude(V(0, 60, 0))
    keep.translate(V(0, -30, 0))
    return sector(EXT_X0, SKID_END, b0, b1, R_IN).common(keep)


def make_mount():
    parts = []
    # end plate (also joins the clip's feet), ears at the upper holes
    parts.append(sector(0.0, PLATE_T, -35.0, 215.0, R_IN))
    for sy in (1, -1):
        parts.append(cyl_x(0.0, EAR_T, sy * HOLE, HOLE, EAR_R).common(cyl_x(-1, EAR_T + 1, 0, 0, R)))
    # the coil clip, made one piece with the mount
    parts.append(clip_shell())
    # the plate joins the clip's feet: each foot is a ring of one radius (4.0, the clip's pad) with a web of the same width running tangentially to the plate (X 0 to the head seat at 2.8, so that the head slots stay open)
    for sy in (1, -1):
        parts.append(foot_web(sy))
    # a flat for the Rx board along the clip's length, on the inside of its shell (the coil lies under the shell, outside it); the coil's leads come round the clip's end (X 50)
    parts.append(box(0.0, 49.9, -11.2, 11.2, -21.6, RX_FLAT_Z).common(cyl_x(-1.0, 51.0, 0, 0, 21.4)))
    # skids: right -27 to 22 degrees (left mirrored); the cradle's ledges (lower part) start at EXT_X0 and grow downwards at 1.05 : 1
    for side in (1, -1):
        a0, a1 = (SKID_A0, SKID_A1) if side > 0 else (180.0 - SKID_A1, 180.0 - SKID_A0)
        parts.append(sector(0.0, 50.4, a0, a1, R_IN))
        parts.append(make_ledge(side))
    m = fuse_all(parts)
    X1 = PCB_X0 + PCB_L
    # the PCB sits in a rebate (its long edges carry pins and parts on both faces, so it is held at the short edges only): ledges under the four corners, a lip over the two bulkhead-end corners,
    # a wedge-faced lip over the two camera-end corners (the board snaps under it)
    m = m.cut(box(PCB_X0 - 0.2, SKID_END + 1, -(PCB_W / 2 + GROOVE_CLEAR), PCB_W / 2 + GROOVE_CLEAR, PCB_BOT - GROOVE_CLEAR, PCB_TOP + GROOVE_CLEAR))
    for sy in (1, -1):
        y0, y1 = (19.3, 22.6) if sy > 0 else (-22.6, -19.3)
        sg = 1.0 if sy > 0 else -1.0
        xe = X1 - 2.3                                                                      # the corner ledge's rear face is a diagonal in plan (1.1 : 1): its wide (outer) end stays at xe, the narrow (inner) end starts later
        m = m.cut(poly_xy([(PCB_X0 + 2.7, sg * 19.3), (PCB_X0 + 2.7, sg * 22.6), (xe, sg * 22.6), (xe + 3.3 * 1.1, sg * 19.3)], PCB_BOT - 6.4, PCB_BOT))   # under the long edges: the parts there (J2, J4, J6, U2, resistors) are free; ledges only at the corners
        # beyond the PCB's edge: nothing between the lips except a wall that grows up at 1.05 : 1 towards the camera-end lip (it carries the lip and prints without support)
        xr0, xr1 = X1 - LIP_L - 12.0, X1 - LIP_L
        ramp = poly_xz([(PCB_X0 + 3.2, -2.2 + ZSH), (xr0, -2.2 + ZSH), (xr1, 9.2 + ZSH), (xr1, 14.0 + ZSH), (PCB_X0 + 3.2, 14.0 + ZSH)], 22.6 if sy > 0 else -30.0, 30.0 if sy > 0 else -22.6)
        m = m.cut(ramp)
        # clear everything above the PCB's top face between the lips
        m = m.cut(box(PCB_X0 + 3.2, X1 - LIP_L, (17.0 if sy > 0 else -30.0), (30.0 if sy > 0 else -17.0), PCB_TOP + GROOVE_CLEAR, 30.0))
        # the camera-end lip: wedge (the top face slopes down to the tip), so the board's corner can press it outwards
        wedge_cut = poly_yz([(16.0, 6.5 + ZSH), (LIP_TIP, 6.5 + ZSH), (23.8, 8.0 + ZSH), (23.8, 30.0), (16.0, 30.0)]) if sy > 0 else poly_yz([(-16.0, 6.5 + ZSH), (-LIP_TIP, 6.5 + ZSH), (-23.8, 8.0 + ZSH), (-23.8, 30.0), (-16.0, 30.0)])
        m = m.cut(wedge_cut_x(wedge_cut, X1 - LIP_L, SKID_END + 1))
        xs, sg = X1 - LIP_L, (1.0 if sy > 0 else -1.0)
        # the diagonal edge is moved LIP_GROW mm towards the board's inside (perpendicular to it): the lip overlaps the corner by more
        k = LIP_GROW / math.hypot(1.0, 1.1)
        ya = 23.8 - k * 1.1                                                                # |Y| at which the moved edge meets X = xs
        tri = poly_xy([(xs - 0.5, sg * 16.0), (xs - 0.5, sg * ya), (xs, sg * ya), (xs + (ya - 16.0) * 1.1, sg * 16.0)], PCB_TOP + GROOVE_CLEAR, 9.8 + ZSH)
        xq = xs + (ya - LIP_TIP) * 1.1                                                       # where the moved diagonal edge reaches the lip's tip line
        m = m.cut(poly_xy([(xq, sg * 16.0), (SKID_END + 1.0, sg * 16.0), (SKID_END + 1.0, sg * LIP_TIP), (xq, sg * LIP_TIP)], PCB_TOP + GROOVE_CLEAR, 9.8 + ZSH))     # the lip ends square at the PCB's end: no acute corner where its diagonal edge met the end face
        m = m.cut(tri)                                                                    # the lip's rear face is a diagonal in plan: the wide (outer) end stays at xs, the narrow (inner) end starts later
        # the board stop: a block at the PCB's end edge (0.2 mm inside the nominal end) with a chamfered top edge (1.1 : 1 in X, so that it prints): the PCB, lowered between the lips, is cammed 0.2 mm towards the bulkhead
        # and ends pressed against the rebate's bulkhead-end wall (0.2 mm clear) with no slack
        xs0, zt = X1 - STOP_INT, PCB_TOP + 0.7                                            # flat top (no chamfer), 0.7 above the PCB: inside the lip, nowhere above its top surface (Z 7.5 and rising)
        stop = poly_xz([(xs0, PCB_BOT - GROOVE_CLEAR), (SKID_END, PCB_BOT - GROOVE_CLEAR), (SKID_END, zt), (xs0, zt)], 20.6 if sy > 0 else -22.6, 22.6 if sy > 0 else -20.6)       # 2 mm from the PCB's corner (the PCB's edge is at Y 22.55)
        m = m.fuse(stop)
    # the battery's pocket (its sides rest on the skids) and the stop at its end: a sloped step
    m = m.cut(box(BAT_X0 - 0.3, BAT_END + BAT_CLEAR, -(BAT_W / 2 + BAT_CLEAR), BAT_W / 2 + BAT_CLEAR, BAT_BOT - BAT_CLEAR, BAT_TOP + 6.0))
    xs = BAT_END + BAT_CLEAR
    wp, yi = BAT_W / 2 + BAT_CLEAR, 11.0                                                  # the stop's slope runs on across the whole ledge (to Y 11, past its inner edge): no wall, and the floor stays at the pocket's floor
    for sg in (1.0, -1.0):
        m = m.cut(poly_xy([(xs, 0.0), (xs, sg * wp), (xs + (wp - yi) * 1.1, sg * yi), (xs + (wp - yi) * 1.1, 0.0)], BAT_BOT - BAT_CLEAR, 3.9))
    # a 45 degree fill of BAT_CHAMFER in the internal corner between the shelf and the pocket's side wall (the battery's edges are chamfered), made before the tie slots and grooves, so that they cut it where they cross it and nothing stands in them
    wp = BAT_W / 2 + BAT_CLEAR
    for sg in (1.0, -1.0):
        tri = Part.Face(Part.makePolygon([V(BAT_X0 - 0.3, sg * wp, BAT_BOT - BAT_CLEAR), V(BAT_X0 - 0.3, sg * (wp - BAT_CHAMFER), BAT_BOT - BAT_CLEAR), V(BAT_X0 - 0.3, sg * wp, BAT_BOT - BAT_CLEAR + BAT_CHAMFER), V(BAT_X0 - 0.3, sg * wp, BAT_BOT - BAT_CLEAR)])).extrude(V(BAT_END + BAT_CLEAR - (BAT_X0 - 0.3), 0, 0))
        m = m.fuse(tri)
    # a cable tie round the battery, mid-way along it (as the spine's tie slots): on each side a slot above the battery and one below the shelf, through the wall, and a recess on the outside between them
    xt = (BAT_X0 + BAT_END) / 2.0
    for sy in (1, -1):
        m = m.cut(box(xt - TIE_W / 2.0, xt + TIE_W / 2.0, min(sy * 19.0, sy * 25.0), max(sy * 19.0, sy * 25.0), TIE_UP[0], TIE_UP[1]))
        m = m.cut(box(xt - TIE_W / 2.0, xt + TIE_W / 2.0, min(sy * 13.0, sy * 21.0), max(sy * 13.0, sy * 21.0), TIE_LOW[0], TIE_LOW[1]))
        a0, a1 = TIE_A0, TIE_A1
        m = m.cut(box(xt - TIE_W / 2.0, xt + TIE_W / 2.0, min(sy * 19.3, sy * (19.55 + TIE_RECESS)), max(sy * 19.3, sy * (19.55 + TIE_RECESS)), TIE_UP[0], -2.0))     # a groove up the pocket wall from the slot to the battery's top, so the tie does not lie in the 0.3 mm beside the battery
        m = m.cut(sector(xt - TIE_W / 2.0, xt + TIE_W / 2.0, a0, a1, R - TIE_RECESS, R + 1.0) if sy > 0 else sector(xt - TIE_W / 2.0, xt + TIE_W / 2.0, 180.0 - a1, 180.0 - a0, R - TIE_RECESS, R + 1.0))
    # the reed switch's clearance (+Y side)
    m = m.cut(box(REED[0] - 0.8, REED[1] + 0.8, REED[2] - 0.8, 30.0, PCB_TOP - 0.1, REED[4] + 0.8))
    # (no slot for the coil's leads: they leave the pocket over its end wall at X 50 and come up between the ledges to the Rx board)
    # the desiccant cage's fin grooves in the ledges' faces (at -56 and -124 degrees): the fins slide in from the camera end; the grooves stop at X GROOVE_X0, which stops the cage
    gd = math.degrees((FIN_PROUD + 0.6) / 22.0)
    m = m.cut(sector(GROOVE_X0, SKID_END + 1.0, CRADLE_A0 - 1.0, CRADLE_A0 + gd, FIN_R0 - 0.2, FIN_R1 + 0.2))
    m = m.cut(sector(GROOVE_X0, SKID_END + 1.0, 180.0 - CRADLE_A0 - gd, 180.0 - CRADLE_A0 + 1.0, FIN_R0 - 0.2, FIN_R1 + 0.2))
    # a rounded stop in each groove, just behind the cage's rear fin end when it is in: the fins click over it
    zone_x0 = CAGE_X0 + 54.0 + DETENT_AHEAD
    for side in (1, -1):
        m = m.fuse(detent(zone_x0, CRADLE_A0 if side > 0 else 180.0 - CRADLE_A0, side, gd))
    # the plugs of J2, J4 and J6 mate from below and their cables run straight down: a pocket for each plug body and a channel for its cable, cut into the skids' (and J2's, the ledge's) inner faces out to NOTCH_R
    for name, x0, x1, y0, y1, rc, zlo, yc, run in plug_specs():
        xc = (x0 + x1) / 2.0
        ring = cyl_x(x0 - 8.0, x1 + 8.0, 0, 0, NOTCH_R)
        floor = PCB_BOT - PLUG_H - 0.2 - POCKET_DEEPER
        extra = NEAR_EXTRA.get(name, 0.0)
        m = m.cut(notch_prism(x0 - 0.5 - extra, x1 + 0.5 + POCKET_FAR_EXTRA.get(name, 0.0), y0, y1, 0.6, floor, PCB_BOT - 0.01).common(ring))
        if name not in NO_CHANNEL:
            m = m.cut(notch_prism(xc - rc - 0.6 - extra, xc + rc + 0.6, yc - rc, yc + rc, 0.6, zlo, floor + 0.3).common(ring))
    for sy in (1, -1):
        m = m.cut(clip_shell.head_slot(sy).common(box(0.0, 6.5, -30, 30, -30, 30)))      # the lower screws' head slots stay open through the webs (the ledges further on keep their link to the clip)
        m = m.cut(cyl_x(-0.1, 2.9, sy * HOLE, -HOLE, M3_CLEAR / 2.0))                    # the lower screws' through holes, through the fills
        m = m.cut(cyl_x(-0.1, EAR_T + 0.1, sy * HOLE, HOLE, M3_CLEAR / 2.0))
        m = m.cut(cyl_x(EAR_T, 14.3, sy * HOLE, HOLE, HEAD_R))
    return m.removeSplitter()


def detent(x, a_face, side, gd):
    """A rounded stop (a sphere's cap, radius DETENT_R, standing DETENT_H out of the groove's deep wall) in the groove at the ledge face angle a_face (the right ledge at -56 degrees; the left is its mirror), at X x.
    The groove spans gd degrees from the face into the ledge; its deep wall is at a_face + side*gd (right: a_face + gd; left: a_face - gd)."""
    r_mid = (FIN_R0 + FIN_R1) / 2.0
    deep = a_face + side * gd
    inward = DETENT_R - DETENT_H                                                    # the sphere's centre lies this far inside the wall
    ac = deep + side * math.degrees(inward / r_mid)
    c = V(x, r_mid * math.cos(math.radians(ac)), r_mid * math.sin(math.radians(ac)))
    ball = Part.makeSphere(DETENT_R, c)
    lo, hi = sorted((a_face - side * 1.0, deep))
    return ball.common(sector(x - DETENT_R - 1.0, x + DETENT_R + 1.0, lo, hi, FIN_R0 - 0.2, FIN_R1 + 0.2))


def notch_prism(xa, xb, ya, yb, ym, z0, z1):
    """A prism along Z over xa..xb and ya..yb (signed Y, margin ym added each side); its far wall (at xb) is a diagonal in plan (1.1 : 1) falling towards the axis, so that it prints standing on its X = 0 face."""
    lo, hi = min(ya, yb) - ym, max(ya, yb) + ym
    sg = 1.0 if (ya + yb) > 0 else -1.0
    y_out, y_in = (hi, lo) if sg > 0 else (lo, hi)
    ext = abs(y_out - y_in) * 1.1
    return poly_xy([(xa, y_out), (xb, y_out), (xb + ext, y_in), (xa, y_in)], z0, z1)


def plug_specs():
    """(name, X0, X1, Y0, Y1, cable radius, lowest Z of the channel, cable's Y, length of its straight run) of the three plugs that mate from below on the long edges (PCB x 50 to 150 is mount X PCB_X0 to PCB_X0 + 100; mount Y = 72.5 - PCB y).
    The plug bodies are the connectors' courtyards; the cable radii are assumed (the Ping cable's jacket, the Celsius cable, the receiver's two wires)."""
    ox = PCB_X0 - 50.0
    return [("J4 laser", 52.67 + ox, 58.23 + ox, -21.97, -7.03, 2.5, -12.0, -14.5, 14.0),
            ("J6 Celsius", 52.67 + ox, 58.23 + ox, 11.02, 21.98, 2.3, -12.0, 16.5, 14.0),
            ("J2 receiver", 91.03 + ox, 97.97 + ox, 16.67, 22.23, 1.0, -9.0, 20.3, 6.0)]


def poly_xz(pts, y0, y1):
    """A prism over the polygon pts [(X, Z)], from Y y0 to y1."""
    w = Part.makePolygon([V(x, y0, z) for x, z in pts] + [V(pts[0][0], y0, pts[0][1])])
    return Part.Face(w).extrude(V(0, y1 - y0, 0))


def poly_yz(pts):
    """A polygon in the Y-Z plane at X = 0 (a Face), to be extruded along X."""
    w = Part.makePolygon([V(0, y, z) for y, z in pts] + [V(0, pts[0][0], pts[0][1])])
    return Part.Face(w)


def wedge_cut_x(face, x0, x1):
    f = face.copy()
    f.translate(V(x0, 0, 0))
    return f.extrude(V(x1 - x0, 0, 0))


# ---- the parts the frame is checked against ------------------------------------------------------------------------------------
def make_pcb():
    return box(PCB_X0, PCB_X0 + PCB_L, -PCB_W / 2, PCB_W / 2, PCB_BOT, PCB_TOP)


def make_pb2():
    c = box(PB2_X0, PB2_X0 + PB2_L, -PB2_CENTRE_W / 2, PB2_CENTRE_W / 2, PCB_TOP, PCB_TOP + PB2_H)
    e = box(PB2_X0, PB2_X0 + PB2_L, -PB2_W / 2, PB2_W / 2, PCB_TOP, PCB_TOP + PB2_EDGE_H)
    return c.fuse(e).removeSplitter()


def make_underside_parts():
    """The tall parts under the PCB (PCB x 50 to 150 is mount X PCB_X0 to PCB_X0 + 100; mount Y = 72.5 - PCB y): the RTC module (8.5 mm), the six-millimetre JST connectors (their courtyards), the boost module (3 mm), the
    fuse (3 mm), and the plugs of J2, J4 and J6 with a straight run of their cables."""
    ox = PCB_X0 - 50.0
    rtc = box(RTC_X0, RTC_X1, -RTC_Y, RTC_Y, PCB_BOT - 8.5, PCB_BOT)
    j4 = box(52.67 + ox, 58.23 + ox, -21.97, -7.03, PCB_BOT - 6.0, PCB_BOT)
    j5 = box(52.67 + ox, 58.23 + ox, -0.47, 10.48, PCB_BOT - 6.0, PCB_BOT)
    j6 = box(52.67 + ox, 58.23 + ox, 11.02, 21.98, PCB_BOT - 6.0, PCB_BOT)
    j3 = box(141.7 + ox, 147.2 + ox, -9.0, 9.0, PCB_BOT - 6.0, PCB_BOT)
    j2 = box(89.0 + ox, 98.0 + ox, 16.7, 22.2, PCB_BOT - 6.0, PCB_BOT)
    u2 = box(135.6 + ox, 147.5 + ox, 5.7, 21.4, PCB_BOT - 3.0, PCB_BOT)
    out = [("RTC module", rtc), ("JST J4 laser", j4), ("JST J5 Bar30", j5), ("JST J6 Celsius", j6), ("JST J3 (camera)", j3), ("JST J2 (receiver)", j2), ("Boost U2", u2)]
    for name, x0, x1, y0, y1, rc, zlo, yc, runl in plug_specs():
        xc = (x0 + x1) / 2.0
        body = box(x0 - PLUG_GROW.get(name, 0.0), x1, y0, y1, PCB_BOT - PLUG_H, PCB_BOT - 6.0)
        run = Part.makeCylinder(rc, runl, V(xc, yc, PCB_BOT - PLUG_H - runl), V(0, 0, 1))
        out.append(("plug " + name, body))
        out.append(("cable " + name, run))
    return out


def make_battery():
    """The battery as measured (2026-11-24): 7.9 mm high in the middle, its top and bottom edges chamfered (45 degrees) so that its side is 4.5 mm thick; it sits on the shelf (bottom at BAT_BOT, the pocket allows 8.5)."""
    h, side = 7.9, 4.5
    c = (h - side) / 2.0
    hw = BAT_W / 2.0
    z0 = BAT_BOT
    pts = [(-hw, z0 + c), (-hw + c, z0), (hw - c, z0), (hw, z0 + c), (hw, z0 + c + side), (hw - c, z0 + h), (-hw + c, z0 + h), (-hw, z0 + c + side), (-hw, z0 + c)]
    w = Part.makePolygon([V(BAT_X0, y, z) for y, z in pts])
    return Part.Face(w).extrude(V(BAT_END - BAT_X0, 0, 0))


def load_cage():
    """The desiccant cage (desiccant_cage.py): base and lid placed on the bore below the battery, end A at CAGE_X0."""
    src = open(CAGE_FILE).read().rsplit("\nmain()", 1)[0] + "\n"
    g = {"__name__": "cage"}
    os.environ["MNT_DIR"] = os.path.dirname(CAGE_FILE)
    exec(compile(src, "desiccant_cage.py", "exec"), g)
    return g["place"](g["make_base"](eye=True), -90.0, CAGE_X0), g["place"](g["make_lid"](), -90.0, CAGE_X0), g["L"]


def make_reed():
    return box(REED[0], REED[1], REED[2], REED[3], PCB_TOP, REED[4])


def make_dongle():
    return box(DONGLE[0], DONGLE[1], -DONGLE[2], DONGLE[2], DONGLE[3], DONGLE[4])


def make_rx_board():
    return rx_envelope(0.0)


def load_clip():
    return clip_shell()


def overhangs(path, bed_x=0.0):
    """Facets that face the bed (normal.x < -0.707) and are not on it: area in 10 mm bins of X (build direction +X, the X = 0 face on the bed)."""
    m = Mesh.Mesh(path)
    bins, total = {}, 0.0
    for f in m.Facets:
        if f.Normal.x < -0.707 and min(p[0] for p in f.Points) > bed_x + 0.05:
            total += f.Area
            k = int(min(p[0] for p in f.Points) // 10) * 10
            bins[k] = bins.get(k, 0.0) + f.Area
    return total, bins


def overhang_clusters(path, bed_x=0.0, top=8):
    m = Mesh.Mesh(path)
    cl = {}
    for f in m.Facets:
        if f.Normal.x < -0.707 and min(p[0] for p in f.Points) > bed_x + 0.05:
            c = [sum(p[i] for p in f.Points) / 3.0 for i in range(3)]
            k = (round(c[0] / 6.0) * 6, round(c[1] / 6.0) * 6, round(c[2] / 6.0) * 6)
            cl[k] = cl.get(k, 0.0) + f.Area
    return sorted(cl.items(), key=lambda kv: -kv[1])[:top]


def print_copy(shape):
    """X = 0 face on the bed: X points up."""
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(0, 1, 0), -90.0)
    b = s.BoundBox
    s.translate(V(-(b.XMin + b.XMax) / 2.0, -(b.YMin + b.YMax) / 2.0, -b.ZMin))
    return s


def main():
    mount = make_mount()
    assert mount.isValid() and mount.Volume > 0
    bb = mount.BoundBox
    print("mount volume %.0f mm3 (%.1f g at 1.3 g/cm3)  solids %d  X %.1f to %.1f  max radius %.2f  usable length %.1f" % (
        mount.Volume, mount.Volume / 1000.0 * 1.3, len(mount.Solids), bb.XMin, bb.XMax, max(math.hypot(v.Point.y, v.Point.z) for v in mount.Vertexes), USABLE))
    others = {"PCB": make_pcb(), "PB2 (11.0 centre, 8.9 edges)": make_pb2(), "battery": make_battery(), "reed switch": make_reed(), "dongle": make_dongle(), "Rx board": make_rx_board()}
    for n, sh in make_underside_parts():
        others[n] = sh
    coil = sector(10.0, 48.4, -90.0 - 46.7, -90.0 + 46.7, 24.8 - 2.5, 24.8)             # the coil's bounding envelope in its pocket
    cage_base, cage_lid, cage_l = load_cage()
    cage = cage_base.fuse(cage_lid)
    for name, sh in others.items():
        print("overlap mount / %-24s %8.3f mm3" % (name, mount.common(sh).Volume))
    print("desiccant cage (X %.1f to %.1f): overlap with the mount %.3f mm3, closest to it %.2f mm; with the battery %.3f; with the coil clip %.3f (closest %.2f mm)" % (
        CAGE_X0, CAGE_X0 + cage_l, mount.common(cage).Volume, mount.distToShape(cage)[0], cage.common(others["battery"]).Volume, cage.common(load_clip()).Volume, cage.distToShape(load_clip())[0]))
    print("layout: PB2-dongle %.3f, battery-RTC %.3f, battery-J3 %.3f, battery-J2 %.3f, battery-U2 %.3f, Rx board-coil %.3f, Rx board-battery %.3f, cage-battery %.3f, battery-coil %.3f mm3" % (
        others["PB2 (11.0 centre, 8.9 edges)"].common(others["dongle"]).Volume, others["battery"].common(others["RTC module"]).Volume, others["battery"].common(others["JST J3 (camera)"]).Volume,
        others["battery"].common(others["JST J2 (receiver)"]).Volume, others["battery"].common(others["Boost U2"]).Volume, others["Rx board"].common(coil).Volume,
        others["Rx board"].common(others["battery"]).Volume, cage.common(others["battery"]).Volume, others["battery"].common(coil).Volume))
    for name in ("PCB", "PB2 (11.0 centre, 8.9 edges)", "battery", "dongle", "Rx board"):
        sh = others[name]
        print("max radius %-24s %.2f (frame 24.5, bore 25.0)" % (name, max(math.hypot(v.Point.y, v.Point.z) for v in sh.Vertexes)))
    print("axial: mount ends at X %.1f of %.1f usable (%.1f mm to spare); PCB ends X %.1f; battery X %.1f to %.1f; camera connector J3 starts X %.1f" % (
        bb.XMax, USABLE, USABLE - bb.XMax, PCB_X0 + PCB_L, BAT_X0, BAT_END, 141.7 + PCB_X0 - 50.0))
    for sy in (1, -1):
        cyl = cyl_x(EAR_T, 14.3, sy * HOLE, HOLE, 1.25)
        print("screw line (%+d, +) blocked by %.3f mm3 (frame), %.3f (PB2), %.3f (PCB)" % (sy, mount.common(cyl).Volume, others["PB2 (11.0 centre, 8.9 edges)"].common(cyl).Volume, others["PCB"].common(cyl).Volume))
    clip = clip_shell()
    for sy in (1, -1):
        led = make_ledge(sy).common(clip)
        bb2 = led.BoundBox if led.Volume > 0 else None
        print("ledge %+d overlaps the coil clip by %.1f mm3, over X %s" % (sy, led.Volume, ("%.1f to %.1f (%.1f mm)" % (bb2.XMin, bb2.XMax, bb2.XLength)) if bb2 else "none"))
    for sy in (1, -1):
        for x1 in (22.0, 50.0):
            cyl = cyl_x(2.8, x1, sy * HOLE, -HOLE, 1.25)
            print("lower screw line (%+d, -) from the head seat to X %.0f: blocked by %.3f mm3 (frame)" % (sy, x1, mount.common(cyl).Volume))
        hole = cyl_x(-0.1, 2.9, sy * HOLE, -HOLE, 1.6)
        print("lower screw through hole (%+d): frame inside it %.3f mm3" % (sy, mount.common(hole).Volume))
    X1c = PCB_X0 + PCB_L
    for sy in (1, -1):
        zone = box(X1c - 8.0, X1c, min(sy * 16.0, sy * 22.5), max(sy * 16.0, sy * 22.5), PCB_TOP, 12.0)
        lv = mount.common(zone)
        print("camera-end lip %+d over the PCB's corner: %.1f mm3 above it; tip Y %s at the PCB's end (X %.1f)" % (
            sy, lv.Volume, "%.1f" % (min(abs(v.Point.y) for v in lv.Vertexes if v.Point.x > X1c - 0.2) if lv.Volume > 0 and any(v.Point.x > X1c - 0.2 for v in lv.Vertexes) else float("nan")), X1c))
        slot = clip_shell.head_slot(sy)
        print("lower head slot %+d: frame inside it %.3f mm3 (X to 22: %.3f)" % (sy, mount.common(slot).Volume, mount.common(slot.common(box(0, 22.0, -30, 30, -30, 30))).Volume))
    os.makedirs(os.path.join(OUT_STL, "print"), exist_ok=True)
    doc = FreeCAD.newDocument("camera_housing_mount")
    o = doc.addObject("Part::Feature", "camera_housing_mount")
    o.Shape = mount
    Mesh.export([o], os.path.join(OUT_STL, "camera_housing_mount.stl"))
    p = doc.addObject("Part::Feature", "camera_housing_mount_print")
    p.Shape = print_copy(mount)
    Mesh.export([p], os.path.join(OUT_STL, "print", "camera_housing_mount_print.stl"))
    t, b = overhangs(os.path.join(OUT_STL, "camera_housing_mount.stl"))
    print("mount overhang area %.0f mm2 (printed with the X = 0 face on the bed); by X (10 mm bins): %s" % (t, ", ".join("%d: %.0f" % (k, v) for k, v in sorted(b.items()))))
    print("largest overhang clusters (X, Y, Z in 6 mm cells: mm2): " + "; ".join("(%d,%d,%d): %.0f" % (k[0], k[1], k[2], v) for k, v in overhang_clusters(os.path.join(OUT_STL, "camera_housing_mount.stl"))))
    others["desiccant cage base"] = cage_base
    others["desiccant cage lid"] = cage_lid
    for name, s in others.items():
        ob = doc.addObject("Part::Feature", name.replace(" ", "_").replace("(", "").replace(")", ""))
        ob.Shape = s
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "camera_housing_mount.FCStd"))


main()
