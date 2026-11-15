# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Bench jig that holds the laser's FC/APC connector pointing at a detector, with the fibre-to-detector distance adjustable.
Fits inside the light-shielding box (at most 150 x 75 x 120 mm).

Five printed parts (all dimensions in mm, built by FreeCAD 1.1.4 in headless mode; X is the optical axis, the fibre end is at
small X, the detector at large X, Z is up):

  base       plate with a rail along the optical axis (75 mm longer at the fibre end since 2026-11-15, to 164 mm in all, so that targets and the
             collimator can be set up to about 100 mm from the sensor), conical lock dimples every 5 mm along both sides, a scale (ticks every 5 mm,
             long every 10 mm and numbered, of the distance from the sensor surface) on the base plate's edges, and two M3 holes with nut traps for the head.
  carriage   (print with its front face, the one towards the camera, flat on the bed) slides on the rail and locks with M3 screws (their tips seat in conical dimples in the rail sides at the 5 to 30 mm
             distances, centred 0.5 mm below the screw axis so the screws also pull the carriage down onto the base); a front plate holds the FC/APC connector (keyed seat for the metal nose;
             the D2.65 plastic support passes through untouched). The plate tapers narrower above the rail.
  target     (print with its rear face, the one towards the laser, flat on the bed) slides on the rail between the collimator and the camera and
             locks in the same dimples; an upright plate holds a thin printed membrane with three slits (0.6 mm wide, 1.5 mm apart) that stand in
             the beam for collimation checks: the slit spacing seen in the reconstructed hologram is the same at every distance in a collimated beam
             and grows in proportion to the distance from the fibre in a diverging one. The membrane's mid-plane is exactly on a 5 mm tick of the scale.
  head_camera  thin upright (print with its front face, the one towards the laser, flat on the bed) that replaces the removed M12 lens holder on the Arducam B0332 sensor board: a 13 x 13 mm rim (1 mm
             wall, 2 mm high) around the sensor and two bosses 18.0 mm apart (horizontal) with pilot holes for the 1.8 mm
             self-tapping screws that held the lens holder. The upright ends at the height of the mounting point.
  head_photodiode  tapering column that finishes in a small block, which the BPW34 straddles (its leads run down the block's
             sides, flying leads are soldered to their ends and run straight back, away from the laser). The diode's active
             face lies on the same plane as the camera sensor, so the rail scale reads true for both heads.

Hardware (all from the DFRobot FIT0224 mounting kit):
  2 x M3 x 10 truss screw + M3 nut   head to base (nut trapped under the base; the head's foot is 4 mm, the base 5 mm)
  2 x M3 x 8 truss screw + M3 nut    carriage lock (and the same again for the target), one on each side or just one (the nut slides up a slot on the inner face of the
                                     wall; the screw from outside threads through it and its tip bears on the rail)
  2 x 1.8 mm self-tapping screws     sensor board to the camera head (the screws that held the lens holder; not in the kit)

Run:  flatpak run --filesystem=<repo> --env=JIG_DIR=<this folder> --command=freecadcmd org.freecad.FreeCAD fibre_jig.py
Writes fibre_jig.FCStd (all parts) and one STL per part into ../../exports/stl/test-jigs/.

Values marked MEASURE are guesses; replace them with measurements of the real parts before printing.
"""
import math
import os

import FreeCAD
import Mesh
import Part

V = FreeCAD.Vector
HERE = os.environ.get("JIG_DIR") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd())
OUT_STL = os.path.normpath(os.path.join(HERE, "..", "..", "exports", "stl", "test-jigs"))

# ---- fibre connector (measured by Alex, 2026-10-21) -------------------------------------------------------------------
# from the fibre tip backwards: plastic support D2.65 x 3.67 long, then the metal nose D5.8 x 3.8 long, then a D6.8 body (the
# knurled locking sleeve fits loosely around it). The key is 2 mm wide x 2 mm long on the nose, flush with the D6.8 part, ending
# 1.8 mm from the nose face (about 5.5 mm from the fibre tip).
SUPPORT_D, SUPPORT_LEN = 2.65, 3.67
NOSE_D, NOSE_LEN = 5.8, 3.8
BODY_D = 6.8
KEY_W, KEY_LEN = 2.0, 2.0
KEY_TOP_R = BODY_D / 2.0     # the key is flush with the D6.8 part
FIT = 0.20                   # diametral clearance for printed bores (adjust after a test print)
PLATE_T = 6.0                # front plate of the carriage that holds the connector
SEAT_DEPTH = 2.0             # D6.8 counterbore from the rear face; the D6.8 step seats on its shoulder
TILT_DEG = 0.0               # yaw of the bore about the vertical axis; 3.71 compensates the APC polish (direction to be found)
# distance from the front face of the plate to the fibre tip: the nose is flush with the shoulder + NOSE_LEN
FERRULE_PROTRUDE = SUPPORT_LEN - (PLATE_T - SEAT_DEPTH - NOSE_LEN)

# ---- layout -----------------------------------------------------------------------------------------------------------
BASE_T = 5.0
BASE_W = 36.0
RAIL_EXT = 75.0                   # the base and rail extend this far behind the original rear end (x = 0), to x = -RAIL_EXT
X_REAR = -RAIL_EXT
RAIL_W, RAIL_H = 14.0, 7.0
Z_RAIL_TOP = BASE_T + RAIL_H
Z_AX = 30.0                       # height of the optical axis above the underside of the base
XS = 61.5                         # x of the detector surface (camera sensor surface / diode active face)
FOOT_L, FOOT_W, FOOT_T = 32.0, 28.0, 4.0     # X_FOOT (the front edge of both heads' foot and the carriage's front stop) is set below
# Both heads share the two bolts, placed behind both uprights (camera 55-60, diode column 67-72) with room all round for a
# truss screw head (about 6 mm across; 3.5 mm radius is kept clear) and a screwdriver.
BOLTS = [(77.0, -6.0), (82.0, 6.0)]
SCREW_HEAD_R = 3.5
M3_CLEAR, M3_NUT_AF, M3_NUT_T = 3.2, 5.8, 2.6

# ---- rail detents: conical dimples in the rail sides where the carriage lock screws land at the 5 to 30 mm distances ---------
DIMPLE_D = 3.4                    # diameter at the rail surface
DIMPLE_DEPTH = DIMPLE_D / 2.0     # 90 degree cone
D_MAX = 105                       # the carriage's farthest tick and dimple (its rear is then 5 mm from the rail's rear end)
DIMPLE_DZ = 0.5                   # the dimple centre is this much lower than the screw axis, so the screw tip also pulls the carriage down

# ---- carriage ---------------------------------------------------------------------------------------------------------
CAR_L, CAR_W = 22.0, 28.0
CAR_CLEAR = 0.25                  # clearance each side on the rail
BODY_TOP = Z_RAIL_TOP + 5.0       # top of the channel block
PLATE_HALF_W = 8.0                # half-width of the plate above the connector's lower edge
PLATE_TOP = Z_AX + 7.5
PLATE_CHAMFER = 3.0

# ---- target (slides on the rail, locked in the dimples; a membrane with slits stands in the beam) ----------------------------------------
TGT_L = 16.0                      # block length (from the rear face of the upright forward, towards the camera)
TGT_UP_T = 2.0                    # upright thickness; the membrane is its rear 0.8 mm, the front 1.2 mm is a pocket
TGT_MEM_T = 0.8
TGT_HALF_W = 10.0
TGT_TOP = Z_AX + 8.5
TGT_WIN_W, TGT_WIN_H = 14.0, 10.0     # the pocket (and the field the slits sit in), centred on the optical axis
SLIT_W, SLIT_PITCH, SLIT_H, SLIT_N = 0.6, 1.5, 8.0, 3
# lock screw axis from the membrane's mid-plane: puts the mid-plane at a distance from the sensor that is a multiple of 5 mm on the
# dimple grid (the dimples are at x = XS - 3.47 - 14 - d, so the axis offset must be 2.53 mm plus a multiple of 5 mm)
TGT_LOCK_FROM_MID = 7.53

# ---- camera head (Arducam B0332 sensor sub-board, from the removed lens holder) -----------------------------------------
CAM_T = 5.0                       # upright thickness
RIM_OUT, RIM_WALL, RIM_H = 13.0, 1.0, 2.0
EAR_PITCH, EAR_D, PILOT_D, PILOT_DEPTH = 18.0, 5.5, 1.5, 6.0
SENSOR_PROTRUDE = 0.5             # the sensor stands 0.5 mm proud of the board's mounting surface (measured by Alex)
WINDOW_D = 9.0
CAM_W = 28.0                      # width at the mounting point (bosses at +-9, dia 5.5)
CAM_TOP = Z_AX + 8.0              # the upright finishes just above the rim
CAM_CHAMFER = 5.0                 # top corners (the bosses' outer edge reaches only Z_AX + 2.75)

# ---- photodiode head (Vishay BPW34, datasheet in CANARY-local/specs/electronics/bpw34.pdf) ---------------------------------
# top-view leaded package, 5.4 x 4.3 x 3.2 mm (L x W x H), active area 3 x 3 mm; the two flat leads leave the sides of the body,
# are bent down 90 degrees 5.1 mm apart (outer), 0.35 mm thick, and end 5.5 mm from the top face, so 2.3 mm below the body.
PD_BODY_H = 3.2
PD_LEAD_EXT = 2.3
PD_LEAD_SPAN, PD_LEAD_T = 5.1, 0.35
BLOCK_W = PD_LEAD_SPAN - 2 * PD_LEAD_T - 0.6   # between the leads with 0.3 mm clearance each side (about 3.8)
BLOCK_H = 3.6
BLOCK_D = PD_LEAD_EXT
PD_T = 5.0                        # column thickness

# ---- helpers ----------------------------------------------------------------------------------------------------------


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(x0, x1, y, z, d):
    return Part.makeCylinder(d / 2.0, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_y(y0, y1, x, z, d):
    return Part.makeCylinder(d / 2.0, y1 - y0, V(x, y0, z), V(0, 1, 0))


def cyl_z(z0, z1, x, y, d):
    return Part.makeCylinder(d / 2.0, z1 - z0, V(x, y, z0), V(0, 0, 1))


def hex_prism_z(z0, z1, x, y, af):
    r = af / math.sqrt(3.0)
    pts = [V(x + r * math.cos(math.radians(60 * i)), y + r * math.sin(math.radians(60 * i)), z0) for i in range(6)]
    pts.append(pts[0])
    return Part.Face(Part.makePolygon(pts)).extrude(V(0, 0, z1 - z0))


def yz_prism(x0, x1, pts):
    """Prism along X between x0 and x1 with the given (y, z) outline."""
    poly = [V(x0, y, z) for (y, z) in pts]
    poly.append(poly[0])
    return Part.Face(Part.makePolygon(poly)).extrude(V(x1 - x0, 0, 0))


def lock_offset_from_front():
    """Distance from the carriage's front edge back to the lock screw axis (the screws sit in the middle of the channel block)."""
    return CAR_L - (CAR_L - PLATE_T) / 2.0


def x_plate_cam():
    """x of the camera upright's front face, so that the sensor surface lies at XS: the board seats on the rim top, which is at
    xf + RIM_H (xf = the upright's rear face), and its sensor protrudes 0.5 mm from that surface towards the fibre."""
    return XS - (CAM_T + RIM_H - SENSOR_PROTRUDE)


# The heads' foot starts at the camera upright's front face (flush, so that face lies flat on the print bed); the carriage's front
# face stops against it.
X_FOOT = XS - (CAM_T + RIM_H - SENSOR_PROTRUDE)
CLOSEST = XS - FERRULE_PROTRUDE - X_FOOT    # closest ferrule-tip-to-detector distance, with the carriage against the foot

# ---- base -------------------------------------------------------------------------------------------------------------


def make_base():
    base_end = X_FOOT + FOOT_L + 2.0
    s = box(X_REAR, base_end, -BASE_W / 2, BASE_W / 2, 0, BASE_T)
    s = s.fuse(box(X_REAR, X_FOOT - 0.2, -RAIL_W / 2, RAIL_W / 2, BASE_T, Z_RAIL_TOP))   # the rail ends just short of the heads' foot
    # scale ticks on the rail top: the tick for distance d (ferrule tip to detector) is where the carriage's front edge sits
    for d in range(5, D_MAX + 5, 5):
        xt = XS - FERRULE_PROTRUDE - d
        if X_REAR < xt < X_FOOT:
            half = RAIL_W / 2 if d % 10 == 0 else RAIL_W / 4
            s = s.cut(box(xt - 0.2, xt + 0.2, -half, half, Z_RAIL_TOP - 0.4, Z_RAIL_TOP + 0.1))
    zd = (BASE_T + Z_RAIL_TOP) / 2.0 - DIMPLE_DZ
    for d in range(0, D_MAX + 5, 5):     # d = 0 is reached by the target only (the carriage stops against the foot at d = 3)
        xd = XS - FERRULE_PROTRUDE - d - lock_offset_from_front()
        if X_REAR < xd < X_FOOT:
            for sgn in (1, -1):
                cone = Part.makeCone(DIMPLE_D / 2.0 + 0.05, 0.0, DIMPLE_DEPTH + 0.05,
                                     V(xd, sgn * (RAIL_W / 2 + 0.05), zd), V(0, -sgn, 0))
                s = s.cut(cone)
    for bx, by in BOLTS:
        s = s.cut(cyl_z(-0.1, BASE_T + 0.1, bx, by, M3_CLEAR))
        s = s.cut(hex_prism_z(-0.1, M3_NUT_T, bx, by, M3_NUT_AF))
    return scale_on_base(s)


def scale_on_base(s):
    """Distance-from-the-sensor scale on the base plate's two edge strips (outside the 28 mm wide carriages): a tick every 5 mm on one side (long
    every 10 mm) and the number of each 10 mm, centred on the tick's position, on the other, engraved 0.4 mm deep. The numbers are skipped if no font is found."""
    y_in, y_out = CAR_W / 2 + 0.5, BASE_W / 2 - 0.2
    for z in range(10, 5 * int((XS - X_REAR) / 5), 5):
        xt = XS - z
        if not (X_REAR + 2 < xt < X_FOOT - 1):
            continue
        y1 = y_out if z % 10 == 0 else y_in + (y_out - y_in) / 2
        s = s.cut(box(xt - 0.2, xt + 0.2, -y1, -y_in, BASE_T - 0.4, BASE_T + 0.1))
    font = next((f for f in ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(f)), None)
    if font:
        for z in range(10, 5 * int((XS - X_REAR) / 5), 10):
            xt = XS - z
            if not (X_REAR + 6 < xt < X_FOOT - 1):
                continue
            try:
                wires = Part.makeWireString(str(z), font, y_out - y_in, 0)
                shapes = []
                for group in wires:
                    faces = [Part.Face(w) for w in group]
                    shapes.append(faces)
                txt = None
                for faces in shapes:
                    # the largest wire of a glyph is its outline, the others are holes (counters): cut them out
                    faces = sorted(faces, key=lambda f: -f.Area)
                    glyph = faces[0]
                    for hole in faces[1:]:
                        glyph = glyph.cut(hole)
                    txt = glyph if txt is None else txt.fuse(glyph)
                bb = txt.BoundBox
                txt.translate(V(xt - (bb.XMin + bb.XMax) / 2.0, y_in - bb.YMin, 0))    # centred on the tick's x (the tick is on the other edge), reading with x to the right
                solid = txt.extrude(V(0, 0, 0.5))
                solid.translate(V(0, 0, BASE_T - 0.4))
                s = s.cut(solid)
            except Exception as e:      # numbers are a convenience: report and carry on
                print("scale number %d skipped: %s" % (z, e))
    return s

# ---- carriage ---------------------------------------------------------------------------------------------------------


def make_carriage():
    """U-channel block on the rail with an upright front plate (PLATE_T thick) that holds the connector; the plate is wide at
    the bottom and narrows above the rail."""
    xc = 0.0
    body_l = CAR_L - PLATE_T
    xp = xc + body_l                  # rear face of the plate
    xf = xp + PLATE_T                 # front face (the end that faces the detector)
    s = box(xc, xf, -CAR_W / 2, CAR_W / 2, BASE_T, BODY_TOP)
    s = s.fuse(yz_prism(xp, xf, [(-CAR_W / 2, BASE_T), (CAR_W / 2, BASE_T), (CAR_W / 2, BODY_TOP),
                                 (PLATE_HALF_W, Z_AX - 7.0), (PLATE_HALF_W, PLATE_TOP - PLATE_CHAMFER),
                                 (PLATE_HALF_W - PLATE_CHAMFER, PLATE_TOP), (-PLATE_HALF_W + PLATE_CHAMFER, PLATE_TOP),
                                 (-PLATE_HALF_W, PLATE_TOP - PLATE_CHAMFER), (-PLATE_HALF_W, Z_AX - 7.0), (-CAR_W / 2, BODY_TOP)]))
    # channel over the rail (open at the bottom)
    s = s.cut(box(xc - 0.1, xf + 0.1, -RAIL_W / 2 - CAR_CLEAR, RAIL_W / 2 + CAR_CLEAR, BASE_T - 0.1, Z_RAIL_TOP + CAR_CLEAR))
    # lock screws: an M3 screw from the outside passes through the wall and threads through an M3 nut held in a slot on the
    # inner face of the wall, so turning the screw drives its tip against the rail (head outside, nut inside). The nut is
    # inserted from below, sliding up the open slot beside the rail, with the carriage off the rail.
    zl = (BASE_T + Z_RAIL_TOP) / 2.0
    xl = xc + body_l / 2
    y_in = RAIL_W / 2 + CAR_CLEAR                        # inner face of the wall
    slot_w = M3_NUT_AF + 0.2
    corner = M3_NUT_AF / math.cos(math.radians(30.0))    # corner-to-corner of the nut
    for sgn in (1, -1):
        ya, yb = (y_in - 0.1, CAR_W / 2 + 0.1) if sgn > 0 else (-CAR_W / 2 - 0.1, -y_in + 0.1)
        s = s.cut(cyl_y(ya, yb, xl, zl, M3_CLEAR))
        na, nb = (y_in - 0.1, y_in + M3_NUT_T) if sgn > 0 else (-y_in - M3_NUT_T, -y_in + 0.1)
        s = s.cut(box(xl - slot_w / 2, xl + slot_w / 2, na, nb, BASE_T - 0.1, zl + corner / 2 + 0.1))
    # connector seat, from the rear face of the plate: D6.8 counterbore, D5.8 nose bore right through (the D2.65 plastic
    # support passes through it untouched), and a keyway 2 mm wide for the key, on the top side
    bore = cyl_x(xp - 0.1, xp + SEAT_DEPTH, 0, Z_AX, BODY_D + FIT)
    bore = bore.fuse(cyl_x(xp + SEAT_DEPTH - 0.1, xf + 0.1, 0, Z_AX, NOSE_D + FIT))
    bore = bore.fuse(box(xp + SEAT_DEPTH - 0.1, xp + SEAT_DEPTH + KEY_LEN + 0.2, -(KEY_W + FIT) / 2, (KEY_W + FIT) / 2,
                         Z_AX, Z_AX + KEY_TOP_R + 0.1))
    if TILT_DEG:
        bore.rotate(V(xp, 0, Z_AX), V(0, 0, 1), TILT_DEG)
    return s.cut(bore)


def target_mid_x(k):
    """x of the target's membrane mid-plane when its lock screws sit over the dimple pair d = 5 k (k = 0 is the one nearest the sensor)."""
    return XS - FERRULE_PROTRUDE - 5 * k - lock_offset_from_front() - TGT_LOCK_FROM_MID


def make_target(xm=0.0):
    """Built with the membrane's mid-plane at xm. Block on the rail (as the carriage's), upright at its rear end whose front face has a pocket
    leaving a 0.8 mm membrane at the rear face (printed on the bed: flat, clean slits), three slits through the membrane."""
    xr = xm - TGT_MEM_T / 2.0                 # rear face of the upright and of the block
    xu = xr + TGT_UP_T                        # front face of the upright
    xf = xr + TGT_L
    s = box(xr, xf, -CAR_W / 2, CAR_W / 2, BASE_T, BODY_TOP)
    s = s.fuse(yz_prism(xr, xu, [(-CAR_W / 2, BASE_T), (CAR_W / 2, BASE_T), (CAR_W / 2, BODY_TOP),
                                 (TGT_HALF_W, Z_AX - 9.0), (TGT_HALF_W, TGT_TOP - PLATE_CHAMFER),
                                 (TGT_HALF_W - PLATE_CHAMFER, TGT_TOP), (-TGT_HALF_W + PLATE_CHAMFER, TGT_TOP),
                                 (-TGT_HALF_W, TGT_TOP - PLATE_CHAMFER), (-TGT_HALF_W, Z_AX - 9.0), (-CAR_W / 2, BODY_TOP)]))
    s = s.cut(box(xr - 0.1, xf + 0.1, -RAIL_W / 2 - CAR_CLEAR, RAIL_W / 2 + CAR_CLEAR, BASE_T - 0.1, Z_RAIL_TOP + CAR_CLEAR))   # channel over the rail
    zl = (BASE_T + Z_RAIL_TOP) / 2.0
    xl = xm + TGT_LOCK_FROM_MID
    y_in = RAIL_W / 2 + CAR_CLEAR
    slot_w = M3_NUT_AF + 0.2
    corner = M3_NUT_AF / math.cos(math.radians(30.0))
    for sgn in (1, -1):                       # lock screws and nut slots, as the carriage's
        ya, yb = (y_in - 0.1, CAR_W / 2 + 0.1) if sgn > 0 else (-CAR_W / 2 - 0.1, -y_in + 0.1)
        s = s.cut(cyl_y(ya, yb, xl, zl, M3_CLEAR))
        na, nb = (y_in - 0.1, y_in + M3_NUT_T) if sgn > 0 else (-y_in - M3_NUT_T, -y_in + 0.1)
        s = s.cut(box(xl - slot_w / 2, xl + slot_w / 2, na, nb, BASE_T - 0.1, zl + corner / 2 + 0.1))
    # pocket in the front face of the upright, leaving the membrane at the rear
    s = s.cut(box(xr + TGT_MEM_T, xu + 0.1, -TGT_WIN_W / 2, TGT_WIN_W / 2, Z_AX - TGT_WIN_H / 2, Z_AX + TGT_WIN_H / 2))
    for i in range(SLIT_N):
        y = (i - (SLIT_N - 1) / 2.0) * SLIT_PITCH
        s = s.cut(box(xr - 0.1, xr + TGT_MEM_T + 0.1, y - SLIT_W / 2, y + SLIT_W / 2, Z_AX - SLIT_H / 2, Z_AX + SLIT_H / 2))
    return s

# ---- heads ------------------------------------------------------------------------------------------------------------


def foot():
    s = box(X_FOOT, X_FOOT + FOOT_L, -FOOT_W / 2, FOOT_W / 2, BASE_T, BASE_T + FOOT_T)
    for bx, by in BOLTS:
        s = s.cut(cyl_z(BASE_T - 0.1, BASE_T + FOOT_T + 0.1, bx, by, M3_CLEAR))
    return s


def make_head_camera():
    xp = x_plate_cam()
    xf = xp + CAM_T                   # the face the sensor board seats against
    ztop_foot = BASE_T + FOOT_T
    s = foot()
    # upright: full width straight down to the foot, ending just above the rim with chamfered top corners
    s = s.fuse(yz_prism(xp, xf, [(-CAM_W / 2, ztop_foot - 0.5), (CAM_W / 2, ztop_foot - 0.5), (CAM_W / 2, CAM_TOP - CAM_CHAMFER),
                                 (CAM_W / 2 - CAM_CHAMFER, CAM_TOP), (-CAM_W / 2 + CAM_CHAMFER, CAM_TOP),
                                 (-CAM_W / 2, CAM_TOP - CAM_CHAMFER)]))
    # rim around the sensor: outer 13 x 13, 1 mm wall, 2 mm high
    rim = box(xf, xf + RIM_H, -RIM_OUT / 2, RIM_OUT / 2, Z_AX - RIM_OUT / 2, Z_AX + RIM_OUT / 2)
    rim = rim.cut(box(xf - 0.1, xf + RIM_H + 0.1, -RIM_OUT / 2 + RIM_WALL, RIM_OUT / 2 - RIM_WALL,
                      Z_AX - RIM_OUT / 2 + RIM_WALL, Z_AX + RIM_OUT / 2 - RIM_WALL))
    s = s.fuse(rim)
    # bosses 18.0 mm apart (horizontal), the same height as the rim, with pilot holes for the 1.8 mm self-tapping screws
    for dy in (-EAR_PITCH / 2, EAR_PITCH / 2):
        s = s.fuse(cyl_x(xf - 0.1, xf + RIM_H, dy, Z_AX, EAR_D))
    for dy in (-EAR_PITCH / 2, EAR_PITCH / 2):
        s = s.cut(cyl_x(xf + RIM_H - PILOT_DEPTH, xf + RIM_H + 0.1, dy, Z_AX, PILOT_D))
    # window to the sensor
    s = s.cut(cyl_x(xp - 0.1, xf + RIM_H + 0.1, 0, Z_AX, WINDOW_D))
    return s


def make_head_photodiode():
    """Column that tapers up to the width of the small block at the block's bottom, then runs straight sided to its top, so the diode's
    flying leads run straight back without a step."""
    x_blk = XS + PD_BODY_H            # the block's front face; the diode body sits in front of it
    x_col = x_blk + BLOCK_D           # the column's front face
    ztop_foot = BASE_T + FOOT_T
    z_top = Z_AX + BLOCK_H / 2
    s = foot()
    z_bot = Z_AX - BLOCK_H / 2
    s = s.fuse(yz_prism(x_col, x_col + PD_T, [(-9.0, ztop_foot - 0.5), (9.0, ztop_foot - 0.5),
                                              (BLOCK_W / 2, z_bot), (BLOCK_W / 2, z_top),
                                              (-BLOCK_W / 2, z_top), (-BLOCK_W / 2, z_bot)]))
    s = s.fuse(box(x_blk, x_col + 0.1, -BLOCK_W / 2, BLOCK_W / 2, Z_AX - BLOCK_H / 2, z_top))
    return s

# ---- build, check, save, export ---------------------------------------------------------------------------------------


def main():
    parts = {"base": make_base(), "carriage": make_carriage(), "target": make_target(),
             "head_camera": make_head_camera(), "head_photodiode": make_head_photodiode()}
    doc = FreeCAD.newDocument("fibre_jig")
    os.makedirs(OUT_STL, exist_ok=True)
    for name, shape in parts.items():
        assert shape.isValid() and shape.Volume > 0, name
        bb = shape.BoundBox
        print("%-16s volume %7.0f mm3  size %5.1f x %5.1f x %5.1f" % (name, shape.Volume, bb.XLength, bb.YLength, bb.ZLength))
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        Mesh.export([obj], os.path.join(OUT_STL, "fibre_jig_%s.stl" % name))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "fibre_jig.FCStd"))
    # print-oriented copies (flat face on the build plate, lowest point at z = 0, centred on the origin in x and y)
    #   camera head: front face (towards the laser) down;  carriage: front face (towards the camera) down;  target: rear face (towards the laser) down;
    #   base and diode head: as built
    print_dir = os.path.join(OUT_STL, "print")
    os.makedirs(print_dir, exist_ok=True)
    rotations = {"head_camera": -90.0, "carriage": 90.0, "target": -90.0, "base": 0.0, "head_photodiode": 0.0}
    for name, angle in rotations.items():
        sh = parts[name].copy()
        if angle:
            sh.rotate(V(0, 0, 0), V(0, 1, 0), angle)
        bb = sh.BoundBox
        sh.translate(V(-(bb.XMin + bb.XMax) / 2.0, -(bb.YMin + bb.YMax) / 2.0, -bb.ZMin))
        obj = doc.addObject("Part::Feature", name + "_print")
        obj.Shape = sh
        path = os.path.join(print_dir, "fibre_jig_%s_print.stl" % name)
        Mesh.export([obj], path)
        m = Mesh.Mesh(path)
        bb = sh.BoundBox
        print("print %-16s %5.1f x %5.1f x %5.1f mm, z from %.1f; mesh solid=%s non-manifold=%s facets=%d" % (
            name, bb.XLength, bb.YLength, bb.ZLength, bb.ZMin, m.isSolid(), m.hasNonManifolds(), m.CountFacets))
    doc.recompute()
    doc.saveAs(os.path.join(HERE, "fibre_jig.FCStd"))
    # fit checks the printed parts cannot show: the assembled jig, with the carriage front against the head's foot
    car = parts["carriage"].copy()
    car.translate(V(X_FOOT - CAR_L, 0, 0))
    for other in ("base", "head_camera", "head_photodiode"):
        print("carriage at the stop vs %-16s overlap volume %.2f mm3" % (other, car.common(parts[other]).Volume))
    for head in ("head_camera", "head_photodiode"):
        print("%-16s vs base overlap volume %.2f mm3 (0 = the head sits on the plate, clear of the rail)" % (
            head, parts["base"].common(parts[head]).Volume))
    # the target (built with its membrane at x = 0) on the nearest and the farthest dimple pair, against the base and the heads
    k_far = D_MAX // 5
    for k in (0, k_far):
        xm = target_mid_x(k)
        t = parts["target"].copy()
        t.translate(V(xm, 0, 0))
        res = ["%s %.2f" % (n, t.common(parts[n]).Volume) for n in ("head_camera", "head_photodiode")]
        res.append("base (rail and plate only) %.2f" % t.common(parts["base"]).Volume)
        print("target on dimple pair %d: membrane mid-plane %.2f mm from the sensor surface, rear face x=%.1f, front of the block x=%.1f; overlap mm3: %s" % (
            k, XS - xm, xm - TGT_MEM_T / 2.0, xm - TGT_MEM_T / 2.0 + TGT_L, "; ".join(res)))
    for head in ("head_camera", "head_photodiode"):
        bb = parts["base"].fuse(parts[head]).fuse(car).BoundBox
        print("assembled with %-16s %.1f x %.1f x %.1f mm (the original box limit was 150 x 75 x 120; the rail is now 75 mm longer)" % (head, bb.XLength, bb.YLength, bb.ZLength))
    for head in ("head_camera", "head_photodiode"):
        worst = 0.0
        for bx, by in BOLTS:
            cap = cyl_z(BASE_T + FOOT_T, BASE_T + FOOT_T + 3.0, bx, by, 2 * SCREW_HEAD_R)   # the screw head and its driver access
            above = box(bx - SCREW_HEAD_R, bx + SCREW_HEAD_R, by - SCREW_HEAD_R, by + SCREW_HEAD_R, BASE_T + FOOT_T, Z_AX + 20.0)
            worst = max(worst, parts[head].common(above).Volume - parts[head].common(cap).Volume * 0.0)
        print("screw head clearance vs %-16s overlap of the column above each bolt: %.2f mm3 (0 = clear)" % (head, worst))
    print("ferrule protrudes %.2f mm from the carriage front face; closest tip-to-detector distance %.1f mm" % (
        FERRULE_PROTRUDE, CLOSEST))
    tip = 8.0 - (CAR_W / 2 - (RAIL_W / 2 + CAR_CLEAR))     # M3 x 8 screw: length beyond the wall's inner face
    print("lock screw (M3 x 8) protrudes %.2f mm past the wall; rail face is %.2f mm away; dimple depth %.2f mm" % (
        tip, CAR_CLEAR, DIMPLE_DEPTH))
    print("dimples (both sides) every 5 mm: d=0 to %d, x = %.2f - d (x = %.1f for d = %d)" % (
        D_MAX, XS - FERRULE_PROTRUDE - lock_offset_from_front(), XS - FERRULE_PROTRUDE - D_MAX - lock_offset_from_front(), D_MAX))
    print("scale on the rail top: carriage front edge distances 5 to %d mm in 5 mm steps; carriage rear at d=%d: x=%.1f (rail starts at x=%.0f)" % (
        D_MAX, D_MAX, XS - FERRULE_PROTRUDE - D_MAX - CAR_L, X_REAR))
    print("target: slit pitch %.1f mm, width %.1f mm, %d slits (outer spacing %.1f mm; the sensor is 3.84 x 2.16 mm)" % (
        SLIT_PITCH, SLIT_W, SLIT_N, SLIT_PITCH * (SLIT_N - 1)))


main()
