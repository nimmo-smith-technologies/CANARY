# SPDX-License-Identifier: CERN-OHL-S-2.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
Paper inserts for the two housings (issue #21): a printed strip of paper that rolls into each acrylic tube, between the tube's bore (radius 25.0) and the parts inside, so that the housings
carry the CANARY branding and the depth rating (and, on the laser housing, a laser warning; on the camera housing, a key to the indicator LEDs) when seen through the clear tube.

  laser insert    the branding on both sides and the warning on top.
  camera insert   the branding on both sides, a key to the indicator LEDs on top, and two windows (cut out) over the LEDs, so that they show through the paper.

The strips are drawn at 1 : 1 on an A4 sheet (landscape): the tube's axis is along the sheet's long side, the camera (window) end of the housing to the right, the circumference across it, with the top of
the housing on the strip's middle line and the seam at the bottom. Print at 100 % (no "fit to page"), cut along the solid line and out the dashed windows, and roll it with the printed face OUTWARD
(towards the tube) so that the print is seen through the acrylic.

Frame: as camera_housing_mount.py (camera insert: X along the tube from the bulkhead end, 0 at the mount's plate, the PCB X 13.5 to 113.5, the PocketBeagle 2 X 22.1 to 77.1 with its USB-C port and its
LEDs at the far end) and laser_cage.py (laser insert: X from the window flange's inner face, the frame behind it at negative X). Lateral position s round the circumference is positive towards +Y (the
right-hand side looking from the camera end with the LEDs up, which is where the green LEDs are); the paper's coordinate is the arc length at radius 25, s = 25 x asin(lateral / 25).

The LED positions are read from the PocketBeagle 2's model (hardware/mechanical/vendor/open-beagle: six LED bodies at the USB-C end): four small LEDs 0.9 mm apart in a row across the board, 1.8 mm from the end
(the green user LEDs), and two 11.9 mm to the other side of the board's middle line (the red ones: power and charge), 2.7 and 3.6 mm from the end. USR1 is the green LED nearest the red ones, USR4 the farthest
(2026-11-26). The wording of the key is the scheme of src/canary/leds.py, a first proposal that may change: check it against that file. The key lists the green LEDs 4 to 1 from the top (as they lie across the strip), with their numbers beside the green window and P and C beside the red one. The camera strip has a mid-grey background; its logo spans X 4.5 to 75 (within 5 mm of the bulkhead, clear of the external clamp at 78 mm).

The CANARY logo is read at run time from docs/branding/canary-logo.svg and not copied into this file or into the repository's exports (the output folder is not tracked): the logo is a trademark (LICENSING.md).

Run:  python3 paper_inserts.py [--out DIR]       (plain Python; the PDFs need Inkscape: it is run through the flatpak `org.inkscape.Inkscape` or as `inkscape`)
Writes camera_insert.svg / .pdf and laser_insert.svg / .pdf (A4 landscape) into DIR (default ../../exports/paper).
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
LOGO = os.path.join(REPO, "docs", "branding", "canary-logo.svg")

R_BORE = 25.0                       # the acrylic tube's bore
PAPER_W = 155.5                     # the strip's width: the bore's circumference (157.1) less 1.6 mm, a gap at the seam (the paper is about 0.1 mm thick)
PAPER_W_GAP = 1.6                   # the gap left at the seam
SHEET_W, SHEET_H = 297.0, 210.0     # A4 landscape
FONT = "DejaVu Sans, Verdana, Arial, sans-serif"
INK, GREY = "#0B2240", "#4B5B6B"

CAMERA_X = (3.0, 117.0)             # the strip's span along the tube: between the mount's plate and the camera cage's ring (X 115.2)
LASER_X = (-114.0, -5.0)            # the strip's span: behind the flange's inner face, to just behind the board clamp
PB2_END_X = 77.1                    # the PocketBeagle 2's USB-C end (PB2_X0 22.1 + 55)
LED_EDGE_ALLOW = 0.7                # the model's copper outline ends this far inside the board's end
GREEN_LAT = (5.75, 6.66, 7.58, 8.49)       # lateral offsets from the board's middle line of the four green LEDs, nearest the red ones first (USR1 to USR4), positive towards the green side
GREEN_FROM_END = 1.84 + LED_EDGE_ALLOW     # mm in from the board's end
RED_LAT = -11.88                           # the two red ones, on the other side of the middle line
RED_FROM_END = (2.65 + LED_EDGE_ALLOW, 3.59 + LED_EDGE_ALLOW)
WINDOW_MARGIN = 2.2                        # a window extends this far beyond the LEDs sideways (in s)
WINDOW_AX_L, WINDOW_AX_R = 3.0, 1.5        # and this far along the tube to the left and to the right (the clamp is at 78 mm, so little room on the right)
GREY_BG = "#E1E4E7"                        # the strips' background: a very light grey (it was #9BA0A5, then #C9CDD1, until the logo printed too faintly on them)
LOGO_X = (4.5, 75.0)                       # the camera strip's logo spans these X (within 5 mm of the bulkhead, ending before the external clamp at 78 mm)

REED_FROM_RED = (10.0, 12.0)                # where the reed switch is, from the middle of the red LEDs: back towards the bulkhead and down the strip (2026-11-29, about)
MAGNET_R = 4.2                             # the ring marking where to hold the magnet
DESICCANT_HALF = 12.0                      # the desiccant cage's cut-out: this far either side of the cage's centre line (its vents span +-24 degrees, +-10.5 mm; the plate 65 degrees)
CAMERA_CAGE_X = (52.5, 106.5)              # the desiccant cage in the camera housing (camera_housing_mount.py CAGE_X0, 54 long), on the bore at the bottom: the cut-outs are at the strip's two long edges
LASER_CAGE_X = (-102.5, -48.5)             # the cage in the laser housing (laser_cage.py PACK_X0 to CAGE_X1), on the top: a window about the top line
LOGO_UP = 0.0                              # the logos sit on the side (the quarter turn)

DEPTH_TEXT = "MAXIMUM DEPTH 100 m"          # on both sides of both strips, below the logo (the depth rating item of issue #33)
DEPTH_S = 52.0                             # the line's distance round the strip from the top line: clear of the logo (to about 46) and of the desiccant keys

SIDE_S = math.pi * R_BORE / 2.0            # the arc length from the top to the side (a quarter turn)


def arc_s(lat):
    return R_BORE * math.asin(lat / R_BORE)


def logo_inner():
    """The logo's markup without its outer <svg> element and comment, with its size."""
    t = open(LOGO).read()
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    m = re.search(r"<svg[^>]*width=\"(\d+)\"[^>]*height=\"(\d+)\"[^>]*>(.*)</svg>\s*$", t, re.S)
    inner = re.sub(r"<rect[^>]*width=\"%s\"[^>]*height=\"%s\"[^>]*/>" % (m.group(1), m.group(2)), "", m.group(3), count=1)      # the logo's white background: left out, so the strip's own colour shows
    mark = re.search(r"<svg x=\"(\d+)\" y=\"(\d+)\"[^>]*>", inner)                       # the mark is a nested SVG that browsers clip at its 64-unit box (the page header shows it so); clip it the same way here
    if mark:
        inner = inner.replace(mark.group(0), "<g transform=\"translate(%s %s)\" clip-path=\"url(#canary-mark-clip)\">" % (mark.group(1), mark.group(2)), 1).replace("</svg>", "</g>", 1)
        inner = "<defs><clipPath id=\"canary-mark-clip\"><rect x=\"0\" y=\"0\" width=\"64\" height=\"64\"/></clipPath></defs>" + inner
    return float(m.group(1)), float(m.group(2)), inner


LOGO_INK_FALLBACK = (58.8, 33.2, 256.0, 45.6)       # the logo's drawn part (x, y, width, height in its own units) if Inkscape cannot be asked


def logo_ink():
    """The bounding box of what the logo actually draws (not its white margin), from Inkscape's query of docs/branding/canary-logo.svg: (x, y, width, height) in the logo's units."""
    cmd = inkscape_cmd()
    if cmd:
        try:
            out = subprocess.run(cmd + ["--query-all", LOGO], capture_output=True, text=True, timeout=60).stdout
            boxes = []
            lw, lh, _ = logo_inner()
            for line in out.splitlines():
                f = line.split(",")
                if len(f) == 5:
                    x, y, w, h = (float(v) for v in f[1:])
                    if not (w >= lw - 1 and h >= lh - 1) and w > 0 and h > 0 and not f[0].startswith(("svg", "tspan")):
                        boxes.append((x, y, x + w, y + h))
            if boxes:
                x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
                return x0, y0, max(b[2] for b in boxes) - x0, max(b[3] for b in boxes) - y0
        except Exception:
            pass
    return LOGO_INK_FALLBACK


class Sheet:
    """One strip on the A4 sheet: x along the tube (to the right), s round the circumference (up on the sheet)."""

    def __init__(self, title, x0, x1, fill="none"):
        self.title, self.x0, self.x1, self.fill = title, x0, x1, fill
        self.l = x1 - x0
        self.left = 20.0
        self.mid = SHEET_H / 2.0 + 4.0
        self.parts = []

    def px(self, x):
        return self.left + (x - self.x0)

    def py(self, s):
        return self.mid - s

    def add(self, svg):
        self.parts.append(svg)

    def text(self, x, s, txt, size=2.6, weight="normal", anchor="start", fill=INK, rot=0.0, extra=""):
        cx, cy = self.px(x), self.py(s)
        tr = " transform=\"rotate(%.1f %.2f %.2f)\"" % (-rot, cx, cy) if rot else ""
        self.add("<text x=\"%.2f\" y=\"%.2f\" font-family=\"%s\" font-size=\"%.2f\" font-weight=\"%s\" text-anchor=\"%s\" fill=\"%s\"%s %s>%s</text>" % (
            cx, cy, FONT, size, weight, anchor, fill, tr, extra, txt))

    def line(self, x0, s0, x1, s1, stroke=INK, w=0.2, dash=""):
        self.add("<line x1=\"%.2f\" y1=\"%.2f\" x2=\"%.2f\" y2=\"%.2f\" stroke=\"%s\" stroke-width=\"%.2f\"%s/>" % (
            self.px(x0), self.py(s0), self.px(x1), self.py(s1), stroke, w, " stroke-dasharray=\"%s\"" % dash if dash else ""))

    def window(self, x0, x1, s0, s1, label):
        """A cut-out: a dashed outline with a light fill."""
        self.add("<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" height=\"%.2f\" rx=\"0.8\" fill=\"#EEF3F7\" stroke=\"%s\" stroke-width=\"0.25\" stroke-dasharray=\"1.2 0.8\"/>" % (
            self.px(x0), self.py(s1), x1 - x0, s1 - s0, INK))
        if label:
            self.text((x0 + x1) / 2.0, s1 + 1.2, label, size=1.9, anchor="middle", fill=GREY)

    def logo(self, x_left, sc, width, flip=False):
        """The logo's drawn part, `width` mm wide with its left end at X = x_left and centred on s = sc; flip turns it half a turn (for the side that is read from the other way up)."""
        _, _, inner = logo_inner()
        ix, iy, iw, ih = logo_ink()
        k = width / iw
        cx, cy = self.px(x_left + width / 2.0), self.py(sc)
        rot = " rotate(180)" if flip else ""
        self.add("<g transform=\"translate(%.2f %.2f)%s scale(%.5f) translate(%.2f %.2f)\">%s</g>" % (cx, cy, rot, k, -(ix + iw / 2.0), -(iy + ih / 2.0), inner))

    def frame(self, notes):
        """The cut outline, the crop marks and the notes in the margins; returns the SVG document."""
        x_l, x_r = self.left, self.left + self.l
        y_t, y_b = self.py(PAPER_W / 2.0), self.py(-PAPER_W / 2.0)
        body = ["<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" height=\"%.2f\" fill=\"%s\" stroke=\"#000\" stroke-width=\"0.3\"/>" % (x_l, y_t, self.l, PAPER_W, self.fill)]
        for x in (x_l, x_r):
            for y in (y_t, y_b):
                sx = -1 if x == x_l else 1
                sy = -1 if y == y_t else 1
                body.append("<path d=\"M %.2f %.2f h %.2f M %.2f %.2f v %.2f\" stroke=\"#000\" stroke-width=\"0.2\" fill=\"none\"/>" % (x + sx * 2.0, y, sx * 5.0, x, y + sy * 2.0, sy * 5.0))
        body.append("<text x=\"%.2f\" y=\"%.2f\" font-family=\"%s\" font-size=\"2.6\" text-anchor=\"end\" fill=\"%s\">top line</text>" % (x_l - 7.0, self.py(0.0) + 0.9, FONT, GREY))
        body.append("<line x1=\"%.2f\" y1=\"%.2f\" x2=\"%.2f\" y2=\"%.2f\" stroke=\"%s\" stroke-width=\"0.25\" stroke-dasharray=\"0.8 0.8\"/>" % (x_l - 6.0, self.py(0.0), x_l, self.py(0.0), GREY))
        y = 34.0
        for i, n in enumerate(notes):                                                # the notes, in the empty part of the sheet
            for ln in textwrap.wrap(n, 58):
                body.append("<text x=\"%.2f\" y=\"%.2f\" font-family=\"%s\" font-size=\"3.1\" font-weight=\"%s\" fill=\"#000\">%s</text>" % (x_r + 14.0, y, FONT, "bold" if i == 0 else "normal", ln))
                y += 4.4
            y += 2.2
        back = "<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" height=\"%.2f\" fill=\"%s\"/>" % (x_l, y_t, self.l, PAPER_W, self.fill) if self.fill != "none" else ""
        body[0] = body[0].replace("fill=\"%s\"" % self.fill, "fill=\"none\"")                 # the outline is drawn over the content, so the colour goes behind it
        return ("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"%.0fmm\" height=\"%.0fmm\" viewBox=\"0 0 %.0f %.0f\">\n<rect width=\"%.0f\" height=\"%.0f\" fill=\"#fff\"/>\n%s\n%s\n%s\n</svg>\n" % (
            SHEET_W, SHEET_H, SHEET_W, SHEET_H, SHEET_W, SHEET_H, back, "\n".join(self.parts), "\n".join(body)))


def branding(sh, x_left, width):
    sh.logo(x_left, -(SIDE_S + LOGO_UP), width, flip=False)          # the side that is read the right way up (the -Y side): its up is the strip's up
    sh.logo(x_left, +(SIDE_S + LOGO_UP), width, flip=True)           # the other side: read from the other way round, so half a turn


def depth_rating(sh, x_mid):
    """The depth rating on both sides, below each logo as it is read (the +s side is read the other way up)."""
    spun(sh, x_mid, -DEPTH_S, DEPTH_TEXT, 3.4, bold=True)
    spun(sh, x_mid, DEPTH_S, DEPTH_TEXT, 3.4, bold=True, flipped=True)


def est(txt, size, bold=False):
    """A rough width of a text in mm (DejaVu Sans), for placing texts side by side and for turning them about their middle."""
    return len(txt) * size * (0.66 if bold else 0.57)


def spun(sh, x_mid, s_mid, txt, size, bold=False, fill=INK, flipped=False):
    """A text centred on (x_mid, s_mid) (s_mid is the middle of the capitals); flipped turns it half a turn about that point (for the side read from the other way up)."""
    cx, cy = sh.px(x_mid), sh.py(s_mid)
    rot = " transform=\"rotate(180 %.2f %.2f)\"" % (cx, cy) if flipped else ""
    sh.add("<text x=\"%.2f\" y=\"%.2f\" font-family=\"%s\" font-size=\"%.2f\" font-weight=\"%s\" text-anchor=\"middle\" fill=\"%s\"%s>%s</text>" % (
        cx, cy + size * 0.36, FONT, size, "bold" if bold else "normal", fill, rot, txt))


def desiccant_key(sh, x, s_mid, flipped, size=1.9):
    """'DESICCANT:  [blue] BLUE - DRY  [red] RED - MOIST' starting at X = x, centred on s_mid; flipped reads the other way up (the order is reversed too)."""
    chip, gap = 2.0, 1.4
    items = [("t", "DESICCANT:", True), ("c", "#1F5FBF", None), ("t", "BLUE - DRY", False), ("c", "#C0302A", None), ("t", "RED - MOIST", False)]
    widths = [est(i[1], size, i[2]) if i[0] == "t" else chip for i in items]
    total = sum(widths) + gap * (len(items) - 1) + (gap - 0.7) * 2        # a little more room before each chip's text
    offs, o = [], 0.0
    for i, w in zip(items, widths):
        offs.append(o)
        o += w + gap + (0.0 if i[0] == "t" else -0.7)
    for i, w, o in zip(items, widths, offs):
        xo = x + (total - o - w if flipped else o)
        if i[0] == "t":
            spun(sh, xo + w / 2.0, s_mid, i[1], size, bold=i[2], flipped=flipped)
        else:
            sh.add("<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" height=\"%.2f\" fill=\"%s\" stroke=\"%s\" stroke-width=\"0.15\"/>" % (sh.px(xo), sh.py(s_mid) - chip / 2.0, chip, chip, i[1], INK))
    return total


def camera():
    sh = Sheet("camera", *CAMERA_X, fill=GREY_BG)
    branding(sh, LOGO_X[0], LOGO_X[1] - LOGO_X[0])       # the logo's drawn part fills X 4.5 to 75, on both sides
    depth_rating(sh, (LOGO_X[0] + LOGO_X[1]) / 2.0)
    # windows over the LEDs
    gs = [arc_s(l) for l in GREEN_LAT]
    g_x = PB2_END_X - GREEN_FROM_END
    gw = (g_x - WINDOW_AX_L - 0.5, g_x + WINDOW_AX_R, min(gs) - WINDOW_MARGIN, max(gs) + WINDOW_MARGIN)
    rs = arc_s(RED_LAT)
    r_x = [PB2_END_X - e for e in RED_FROM_END]
    rw = (min(r_x) - WINDOW_AX_L, max(r_x) + WINDOW_AX_R, rs - WINDOW_MARGIN - 0.3, rs + WINDOW_MARGIN + 0.3)
    sh.window(*gw, label="")
    sh.window(*rw, label="")
    depth = DESICCANT_HALF - (PAPER_W_GAP / 2.0)                  # the cage is at the bottom, where the strip's edges meet: a notch in each long edge
    sh.window(CAMERA_CAGE_X[0], CAMERA_CAGE_X[1], PAPER_W / 2.0 - depth, PAPER_W / 2.0, label="")
    sh.window(CAMERA_CAGE_X[0], CAMERA_CAGE_X[1], -PAPER_W / 2.0, -PAPER_W / 2.0 + depth, label="")
    key_s = PAPER_W / 2.0 - depth / 2.0                           # the key for the desiccant's colours, beside each notch (the +s side is read the other way up)
    desiccant_key(sh, 4.5, key_s, flipped=True)
    desiccant_key(sh, 4.5, -key_s, flipped=False)
    # numbers beside the green window, 4 at the top to 1 at the bottom as the LEDs lie: the LEDs are only 0.9 mm apart, so the numbers are spread 3 mm apart about their middle,
    # each with a short line to its LED's place on the window's edge
    gmid = (max(gs) + min(gs)) / 2.0
    for n, sv in zip((1, 2, 3, 4), gs):
        sn = gmid + (n - 2.5) * 3.0
        sh.text(gw[0] - 3.2, sn - 0.7, str(n), size=2.2, weight="bold", anchor="end", fill="#0B3D14")
        sh.line(gw[0] - 2.8, sn, gw[0], sv, stroke="#0B3D14", w=0.18)
    sh.text(rw[0] - 0.9, rs - 0.7, "P", size=2.2, weight="bold", anchor="end", fill="#5A0F0B")
    sh.text(rw[1] + 0.9, rs - 0.7, "C", size=2.2, weight="bold", anchor="start", fill="#5A0F0B")
    # the key, on top, to the left of the windows (reading along the tube, left to right), all within 75 mm of the bulkhead
    kx = 7.0
    top = 18.0
    sh.text(kx, top, "STATUS LEDs", size=3.4, weight="bold")
    lines = [
        ("GREEN", True),
        ("4  warning: off = all well, slow blink = battery", False),
        ("     low, fast = fault, steady = shutting down", False),
        ("3  WiFi: steady = up, fast blink = client", False),
        ("2  camera: steady = sampling, flash = a frame,", False),
        ("     slow blink = starting or in use", False),
        ("1  heartbeat: the system is running", False),
    ]
    y = top - 4.4
    for txt, bold in lines:
        sh.text(kx, y, txt, size=2.2, weight="bold")                 # the green LEDs' key lines are bold
        y -= 3.5
    sh.text(kx, rs - 0.4, "RED: P = power, C = charging", size=2.2, weight="bold")
    # where to hold the magnet that switches the instrument on and off: a ring over the reed switch (about 10 mm back and 12 mm down from the red LEDs), with one line of text
    rx = sum(r_x) / len(r_x) - REED_FROM_RED[0]
    reed_s = rs - REED_FROM_RED[1]
    cx, cy = sh.px(rx), sh.py(reed_s)
    sh.add("<circle cx=\"%.2f\" cy=\"%.2f\" r=\"%.2f\" fill=\"none\" stroke=\"%s\" stroke-width=\"0.7\"/><circle cx=\"%.2f\" cy=\"%.2f\" r=\"0.7\" fill=\"%s\"/>" % (cx, cy, MAGNET_R, INK, cx, cy, INK))
    sh.text(kx, reed_s - 0.7, "ON / OFF: hold the magnet here", size=2.2, weight="bold")
    sh.line(kx + 44.0, reed_s, rx - MAGNET_R - 0.8, reed_s, stroke=INK, w=0.5)
    sh.add("<polygon points=\"%.2f,%.2f %.2f,%.2f %.2f,%.2f\" fill=\"%s\"/>" % (sh.px(rx - MAGNET_R - 0.3), sh.py(reed_s), sh.px(rx - MAGNET_R - 2.3), sh.py(reed_s) - 1.0, sh.px(rx - MAGNET_R - 2.3), sh.py(reed_s) + 1.0, INK))
    notes = ["CANARY camera housing: paper insert",
             "A4, print at 100 % (no scaling). Cut along the solid line and out the two dashed windows and the two dashed notches at the edges (the notches together leave the desiccant cage at the bottom visible). Roll with the printed face OUTWARD (towards the tube), the seam at the bottom, the camera (window) end to the right and the top line up, so that the LEDs show through the windows.",
             "Windows: green %.1f to %.1f mm and red %.1f to %.1f mm either side of the top line, along the tube from X %.1f to %.1f mm (from the bulkhead end's plate); the strip spans X %.0f to %.0f." % (
                 gw[2], gw[3], rw[2], rw[3], min(gw[0], rw[0]), max(gw[1], rw[1]), CAMERA_X[0], CAMERA_X[1]),
             "The ring marks the reed switch, about %.0f mm back and %.0f mm down the strip from the red LEDs: hold the on-off magnet on the tube there." % REED_FROM_RED]
    return sh.frame(notes), sh


def triangle(sh, xc, sc, side=24.0):
    """The laser warning symbol: a yellow triangle with a black border and the beam symbol (a point with rays), centred at (xc, sc)."""
    h = side * math.sqrt(3.0) / 2.0
    cx, cy = sh.px(xc), sh.py(sc)
    apex, bl, br = (cx, cy - 2.0 * h / 3.0), (cx - side / 2.0, cy + h / 3.0), (cx + side / 2.0, cy + h / 3.0)
    sh.add("<polygon points=\"%.2f,%.2f %.2f,%.2f %.2f,%.2f\" fill=\"#FFD400\" stroke=\"#000\" stroke-width=\"%.2f\" stroke-linejoin=\"round\"/>" % (apex + bl + br + (side * 0.045,)))
    k = side / 24.0                                                   # the rays were drawn for a 24 mm triangle: scaled to the size
    ox, oy = cx, cy + h * 0.2                                         # the point source
    rays = []
    for ang in (-60, -35, -12, 12, 35, 60):                           # a fan of rays upwards and outwards
        a = math.radians(ang - 90.0)
        rays.append("<line x1=\"%.2f\" y1=\"%.2f\" x2=\"%.2f\" y2=\"%.2f\" stroke=\"#000\" stroke-width=\"%.2f\" stroke-linecap=\"round\"/>" % (
            ox + 2.2 * k * math.cos(a), oy + 2.2 * k * math.sin(a), ox + 8.6 * k * math.cos(a), oy + 8.6 * k * math.sin(a), side * 0.04))
    sh.add("".join(rays) + "<circle cx=\"%.2f\" cy=\"%.2f\" r=\"%.2f\" fill=\"#000\"/>" % (ox, oy, side * 0.065))


def warning(sh, x0, sc, flipped, side=15.0):
    """The warning on the strip about s = sc: the symbol at the left, 'LASER' and the sentence beside it, and an arrow to the right that points to +X (the window end). Flipped, the symbol
    and the block of texts are turned half a turn for reading from the other side (the lines swap places, 'LASER' and the arrow with them), but the arrow still points to +X."""
    h = side * math.sqrt(3.0) / 2.0
    n0 = len(sh.parts)
    triangle(sh, x0 + side / 2.0, sc - h / 6.0, side=side)
    if flipped:
        items = sh.parts[n0:]
        del sh.parts[n0:]
        sh.add("<g transform=\"rotate(180 %.2f %.2f)\">%s</g>" % (sh.px(x0 + side / 2.0), sh.py(sc), "".join(items)))
    tx = x0 + side + 3.0
    big, small, step = 4.2, 2.1, 2.9
    lines = textwrap.wrap("See the user manual before operating or opening.", 26)
    cap_big = 0.73 * big
    big_gap = cap_big + 1.1                                          # LASER's baseline to the first line's baseline
    bottom = -(big_gap + step * (len(lines) - 1)) - 0.5
    b0 = sc - (cap_big + bottom) / 2.0                               # LASER's baseline so that the block is centred on the symbol
    wl = est("LASER", big, True) * 1.2
    ww = [est(ln, small) for ln in lines]
    p_right = tx + max([wl] + ww)                                    # the block's right edge (flipped texts are lined up to it)
    spans = [(wl, b0 + cap_big / 2.0, "LASER", big, True)] + [(w, b0 - big_gap - step * i + small * 0.36, ln, small, False) for i, (w, ln) in enumerate(zip(ww, lines))]
    for w, ymid, txt, size, bold in spans:
        xm = (p_right - w / 2.0) if flipped else (tx + w / 2.0)
        spun(sh, xm, (2.0 * sc - ymid) if flipped else ymid, txt, size, bold=bold, flipped=flipped)   # flipped: the block is turned half a turn, so its lines run in the opposite order down the strip
    ay = b0 + cap_big / 2.0
    if flipped:
        ay = 2.0 * sc - ay                                           # the arrow stays level with 'LASER'
    ax0 = (p_right if flipped else tx + wl) + 2.5
    ax1 = ax0 + 9.0
    sh.line(ax0, ay, ax1 - 2.6, ay, stroke=INK, w=0.7)                # the shaft stops inside the head, so that the tip is a point
    sh.add("<polygon points=\"%.2f,%.2f %.2f,%.2f %.2f,%.2f\" fill=\"%s\"/>" % (sh.px(ax1), sh.py(ay), sh.px(ax1) - 3.0, sh.py(ay) - 1.8, sh.px(ax1) - 3.0, sh.py(ay) + 1.8, INK))


def laser():
    sh = Sheet("laser", *LASER_X, fill=GREY_BG)
    x0 = LASER_X[0] + 1.5                                           # the content spans 1.5 to 72 mm from the strip's rear end, as on the camera strip (75 mm from the bulkhead)
    branding(sh, x0, LOGO_X[1] - LOGO_X[0])
    depth_rating(sh, x0 + (LOGO_X[1] - LOGO_X[0]) / 2.0)
    sh.window(LASER_CAGE_X[0], LASER_CAGE_X[1], -DESICCANT_HALF, DESICCANT_HALF, label="")        # the desiccant cage, on the top
    # the warning, repeated on both sides of the window, in the band between the window and the logo; the +s side is read the other way up, and the arrow always points to the window end (+X)
    band = (DESICCANT_HALF + (SIDE_S + LOGO_UP - 6.3)) / 2.0
    for sc, flipped in ((band, True), (-band, False)):
        warning(sh, x0, sc, flipped)
        desiccant_key(sh, LASER_CAGE_X[0], sc * (DESICCANT_HALF + 2.0) / band, flipped)
    notes = ["CANARY laser housing: paper insert",
             "A4, print at 100 %% (no scaling). Cut along the solid line and out the dashed window (the desiccant cage on top, X %.1f to %.1f mm, %.0f mm either side of the top line). Roll with the printed face OUTWARD (towards the tube), the seam at the bottom, the window end of the housing to the right and the top line up." % (LASER_CAGE_X[0], LASER_CAGE_X[1], DESICCANT_HALF),
             "The strip spans X %.0f to %.0f mm from the window flange's inner face; all the content is within 75 mm of the rear end (the external clamp and the lock ring hide the window end). The warning is generic (see the user manual); its wording and symbol are to be confirmed." % (LASER_X[0], LASER_X[1])]
    return sh.frame(notes), sh


def inkscape_cmd():
    if shutil.which("inkscape"):
        return ["inkscape"]
    if shutil.which("flatpak"):
        return ["flatpak", "run", "--filesystem=%s" % REPO, "--filesystem=/tmp", "--command=inkscape", "org.inkscape.Inkscape"]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.normpath(os.path.join(HERE, "..", "..", "exports", "paper")))
    ap.add_argument("--no-pdf", action="store_true", help="write the SVG files only")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    ink = None if args.no_pdf else inkscape_cmd()
    for name, (svg, sh) in (("camera_insert", camera()), ("laser_insert", laser())):
        path = os.path.join(args.out, name + ".svg")
        open(path, "w").write(svg)
        print("%s: strip %.1f x %.1f mm, tube X %.1f to %.1f" % (path, sh.l, PAPER_W, sh.x0, sh.x1))
        if ink:
            r = subprocess.run(ink + [path, "--export-type=pdf", "--export-text-to-path", "--export-filename=" + os.path.join(args.out, name + ".pdf")], capture_output=True, text=True)
            print("   pdf: %s" % ("written" if r.returncode == 0 else "failed: " + r.stderr[-200:]))
    print("window sizes and positions are in the notes printed in each sheet's margin")


if __name__ == "__main__":
    main()
