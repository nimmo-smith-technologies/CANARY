"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

Collimating the laser with the flange trough and its two-slit target (hardware/mechanical/parts/test-jigs/flange_trough.py, issue #5): where the
target stands, and what the pitches of its slits' diffraction patterns say about the beam and about the three focus screws of the collimator.

The flange trough holds the laser flange (with the collimator) in groove 0 and the camera flange in groove a (a = 3 to 7), and the target in one of
the target grooves between them: kA, beside main groove k at the laser side, and kB, beside main groove k + 1 at the camera side. The slit
pattern on the sensor is magnified by the beam's spread: for a point source at distance Z_s from the sensor plane the pitch of a target at distance z
from the sensor is s_t Z_s / (Z_s - z), so 1 / pitch is a straight line in z, and a collimated beam (Z_s infinite) gives the same pitch everywhere.
Measured at two distances (near and far from the sensor), the ratio r = pitch far / pitch near gives the distance from the far target to the source,
L_f = (z_far - z_near) / (r - 1) (positive: the beam is spreading; negative: it is converging).

The source is the image of the fibre's tip in the lens. A tip a distance d inside the lens's focal point makes a spreading beam that appears to come from
f^2 / d in front of the lens (Newton's equation), so the fibre has to move away from the lens by d = f^2 / L_l to collimate a beam that appears to
come from distance L_l, and towards it (a negative distance) for a converging beam. The collar of the collimator carries the fibre connector and moves
0.5 mm for a turn of its three screws (clockwise moves it towards the lens).

Standard library only (the numbers are all it needs).
"""
import math

# ---- the flange trough (flange_trough.py: keep the two in step) ----------------------------------------------------------------------------
COLLAR_LEN, WINDOW_T = 7.9, 6.35          # the flange's collar and the window that stands on it
D_NOMINAL, SEP_STEPS = 50.0, 3            # the instrument's sample path, and the grooves it spans
PITCH = (D_NOMINAL + 2.0 * WINDOW_T + COLLAR_LEN) / SEP_STEPS     # between the grooves' mid-planes
GROOVE_W = COLLAR_LEN + 0.3
TGT_T, TG_W, TG_WALL, TGT_MEM_T = 2.5, 2.8, 1.5, 0.8
SENSOR_FROM_FACE = 21.5 - 15.0            # the sensor's surface is this far inside the camera flange's window face
LENS_APEX_FROM_FACE = 1.0                 # the collimator lens's apex is this far inside the laser flange's window face (the lens's rear principal plane is at its apex)
N_GROOVES = 8
SPACINGS = tuple(range(SEP_STEPS, N_GROOVES))       # the camera flange's groove: 3 is the instrument's own 50 mm
DEFAULT_SPACING = 6                       # the windows' outer faces would be 120.6 mm apart: a long baseline for the pitch ratio
SLIT_PITCH_MM = 1.984                     # the printed target's slit pitch (design 2.0 mm; fitted 1.9835 mm in the report of 2026-11-19)

# ---- the collimator (collimator_v1.py) ---------------------------------------------------------------------------------------------------
F_EFF_MM = 46.4                           # the lens's effective focal length at the laser's wavelength
SCREW_MM_PER_TURN = 0.5                   # the collar's travel for one turn of the three screws
GOOD_MM = 0.10                            # the fibre's distance from the right place, within which the beam counts as collimated (a radius of curvature beyond 20 m)
FAIR_MM = 0.30                            # ... and within which it is acceptable for now (beyond 7 m)

GROOVE_X = [k * PITCH for k in range(N_GROOVES)]          # the grooves' mid-planes (the trough's own offset does not matter)


def spacing_gap_mm(spacing):
    """The distance between the windows' outer faces with the camera flange in groove `spacing` and the laser flange in groove 0."""
    return spacing * PITCH - 2.0 * WINDOW_T - COLLAR_LEN


def _sensor_x(spacing):
    return GROOVE_X[spacing] - COLLAR_LEN / 2.0 + SENSOR_FROM_FACE


def _lens_x():
    return GROOVE_X[0] + COLLAR_LEN / 2.0 - LENS_APEX_FROM_FACE


def target_x(label):
    """x of the target membrane's mid-plane in the target groove `label` ("0A", "5B"...): the membrane is on the laser side of the target."""
    k, side = int(label[:-1]), label[-1]
    if side == "A":
        return GROOVE_X[k] + GROOVE_W / 2.0 + TG_WALL + TG_W / 2.0 - TGT_T / 2.0 + TGT_MEM_T / 2.0
    if side == "B":
        return GROOVE_X[k + 1] - GROOVE_W / 2.0 - TG_WALL - TG_W / 2.0 - TGT_T / 2.0 + TGT_MEM_T / 2.0
    raise ValueError("a target groove is a number and A or B")


def positions(spacing=DEFAULT_SPACING):
    """The target grooves between the two flanges, nearest the laser first: [{"label", "z_mm" (from the sensor surface to the membrane), "lens_mm" (from the lens's apex)}]."""
    if spacing not in SPACINGS:
        raise ValueError("the camera flange goes in groove {} to {}".format(SPACINGS[0], SPACINGS[-1]))
    sx, lx = _sensor_x(spacing), _lens_x()
    out = []
    for k in range(spacing):
        for side in "AB":
            label = "{}{}".format(k, side)
            x = target_x(label)
            out.append({"label": label, "z_mm": round(sx - x, 3), "lens_mm": round(x - lx, 3)})
    return out


def position(spacing, label):
    for p in positions(spacing):
        if p["label"] == label:
            return p
    raise ValueError("no target groove {} with the camera flange in groove {}".format(label, spacing))


def default_labels(spacing=DEFAULT_SPACING):
    """(near, far): the target groove nearest the sensor and the one nearest the laser."""
    pos = positions(spacing)
    return min(pos, key=lambda p: p["z_mm"])["label"], max(pos, key=lambda p: p["z_mm"])["label"]


def layout(spacing=DEFAULT_SPACING):
    return {"spacing": spacing, "gap_mm": round(spacing_gap_mm(spacing), 2), "positions": positions(spacing),
            "near": default_labels(spacing)[0], "far": default_labels(spacing)[1]}


# ---- from the measured pitches to the beam and the screws ---------------------------------------------------------------------------
def _fibre_move(ratio, baseline, lens_to_far):
    """How far the fibre has to move away from the lens (mm; negative: towards it) for the far / near pitch ratio, or None where the formula has no answer."""
    dr = ratio - 1.0
    denom = baseline + dr * lens_to_far
    if abs(denom) < 1e-9:
        return None
    return F_EFF_MM ** 2 * dr / denom


def fit_line(points):
    """Weighted straight line through points (z, q, sigma_q): q = a - b z. Returns (a, b, cov) with cov the 2 x 2 covariance of (a, b), or None for fewer than two distinct z."""
    w = [1.0 / max(s, 1e-12) ** 2 for _, _, s in points]
    sw = sum(w)
    sz = sum(wi * z for wi, (z, _, _) in zip(w, points))
    szz = sum(wi * z * z for wi, (z, _, _) in zip(w, points))
    sq = sum(wi * q for wi, (_, q, _) in zip(w, points))
    szq = sum(wi * z * q for wi, (z, q, _) in zip(w, points))
    det = sw * szz - sz * sz
    if det <= 0:
        return None
    a = (szz * sq - sz * szq) / det
    slope = (sw * szq - sz * sq) / det
    cov = ((szz / det, -sz / det), (-sz / det, sw / det))
    return a, -slope, cov


def analyse(measurements):
    """The collimation from the measured pitches: a list of {"label", "z_mm", "lens_mm", "pitch_mm", "pitch_err_mm"}, two or more at different distances.
    Returns the report's numbers: the far / near pitch ratio (from the straight line through 1 / pitch against z, with its error), the beam's spread,
    where the fibre has to move and the screw turns that does, and a verdict."""
    pts = sorted((m for m in measurements if m.get("pitch_mm")), key=lambda m: m["z_mm"])
    if len(pts) < 2 or pts[-1]["z_mm"] - pts[0]["z_mm"] < 1.0:
        raise ValueError("two measurements at different distances are needed")
    near, far = pts[0], pts[-1]
    baseline = far["z_mm"] - near["z_mm"]
    line = fit_line([(m["z_mm"], 1.0 / m["pitch_mm"], max(m.get("pitch_err_mm") or 0.0, 1e-6) / m["pitch_mm"] ** 2) for m in pts])
    if line is None:
        raise ValueError("the measurements are at the same distance")
    a, b, cov = line

    def ratio_of(av, bv):
        return (av - bv * near["z_mm"]) / (av - bv * far["z_mm"])      # pitch far / pitch near = q_near / q_far

    ratio = ratio_of(a, b)
    # the error of the ratio: the line's covariance carried through the ratio's partial derivatives
    qn, qf = a - b * near["z_mm"], a - b * far["z_mm"]
    d_a = (qf - qn) / qf ** 2
    d_b = (-near["z_mm"] * qf + far["z_mm"] * qn) / qf ** 2
    var = d_a * d_a * cov[0][0] + 2.0 * d_a * d_b * cov[0][1] + d_b * d_b * cov[1][1]
    ratio_err = math.sqrt(max(var, 0.0))
    move = _fibre_move(ratio, baseline, far["lens_mm"])
    lo = _fibre_move(ratio - ratio_err, baseline, far["lens_mm"])
    hi = _fibre_move(ratio + ratio_err, baseline, far["lens_mm"])
    move_err = abs(hi - lo) / 2.0 if lo is not None and hi is not None else None
    dr = ratio - 1.0
    source_mm = None if abs(dr) < 1e-12 else baseline / dr + far["lens_mm"]        # the apparent source's distance in front of the lens (negative: a focus beyond it)
    out = {"near": near["label"], "far": far["label"], "baseline_mm": baseline, "points": len(pts), "ratio": ratio, "ratio_err": ratio_err,
           "change_pct_per_100mm": 100.0 * dr * 100.0 / baseline, "source_mm": source_mm,
           "spreading": None if abs(dr) < 1e-12 else dr > 0, "move_mm": move, "move_err_mm": move_err,
           "turns": None if move is None else abs(move) / SCREW_MM_PER_TURN,
           "turns_err": None if move_err is None else move_err / SCREW_MM_PER_TURN,
           "direction": None if move is None else ("anticlockwise" if move > 0 else "clockwise"),
           "line": {"a": a, "b": b}}       # 1 / pitch = a - b z
    out.update(verdict(out))
    return out


def verdict(a):
    """{"verdict": "collimated" | "close" | "adjust" | "unknown", "summary": text} for the analysis `a`."""
    move, err = a["move_mm"], a["move_err_mm"]
    if move is None:
        return {"verdict": "unknown", "summary": "The measurements do not give a result."}
    m = abs(move)
    if m <= GOOD_MM or (err is not None and m <= 2.0 * err and m <= FAIR_MM):
        return {"verdict": "collimated", "summary": "Collimated: the fibre is within {:.2f} mm of the right place.".format(max(m, GOOD_MM))}
    if m <= FAIR_MM:
        return {"verdict": "close", "summary": "Close: the fibre is about {:.2f} mm ({:.1f} turns) from the right place.".format(m, m / SCREW_MM_PER_TURN)}
    return {"verdict": "adjust", "summary": "Not collimated: the fibre is about {:.2f} mm ({:.1f} turns) from the right place.".format(m, m / SCREW_MM_PER_TURN)}


def advice(a):
    """The instruction for the screws as one sentence (a number of turns of all three, in the direction that moves the fibre the right way)."""
    if a["move_mm"] is None:
        return "No adjustment can be worked out from these measurements."
    if a["verdict"] == "collimated":
        return "No adjustment is needed."
    turns = a["turns"]
    towards = a["direction"] == "clockwise"
    return "Turn all three focus screws {:.2f} turns {} (the fibre moves {:.2f} mm {} the lens), a little at a time and by the same amount, then measure the far position again.".format(
        turns, a["direction"], abs(a["move_mm"]), "towards" if towards else "away from")
