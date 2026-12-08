# SPDX-License-Identifier: CC-BY-SA-4.0
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"""
The quick-start card (issue #46): one A4 landscape sheet, two A5 panels side by side, to be printed one-sided at 100 %, folded on the
centre marks with the print outwards and laminated.

The wording is in the two functions side_1() and side_2(). The logo and the laser warning symbol come from the paper inserts' script
(hardware/mechanical/parts/housing-inserts/paper_inserts.py); the logo is a trademark and is not kept elsewhere in the tree, so the output folder is not tracked.

Run:  python3 quick_start_card.py       (needs Inkscape)
Writes exports/quick_start_card.pdf and its SVG.
"""
import os
import subprocess
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "hardware", "mechanical", "parts", "housing-inserts"))
sys.dont_write_bytecode = True
import paper_inserts as pi  # noqa: E402

SHEET_W = 297.0                       # A4 landscape
W, H, M = 148.0, 210.0, 8.0          # one A5 panel and its margin, mm
FONT, INK, BAR = "DejaVu Sans", "#111111", "#FFD400"


class Page:
    def __init__(self):
        self.parts, self.y = [], M

    px = staticmethod(lambda x: x)   # px, py and add: what paper_inserts.triangle() draws with
    py = staticmethod(lambda y: y)

    def add(self, svg):
        self.parts.append(svg)

    def text(self, x, y, txt, size=3.2, bold=False, anchor="start"):
        self.add('<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" font-weight="%s" text-anchor="%s" fill="%s">%s</text>' % (
            x, y, FONT, size, "bold" if bold else "normal", anchor, INK, txt.replace("&", "&amp;").replace("<", "&lt;")))

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=0.4, rx=1.5):
        self.add('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s" stroke="%s" stroke-width="%.2f"/>' % (x, y, w, h, rx, fill, stroke, sw))

    def para(self, txt, x=M, size=3.7, bold=False, width=W - 2 * M, gap=1.4):
        for ln in textwrap.wrap(txt, int(width / (size * (0.59 if bold else 0.527)))):
            self.y += size * 1.32
            self.text(x, self.y, ln, size, bold)
        self.y += gap

    def heading(self, txt):
        self.y += 2.0
        self.rect(M, self.y, W - 2 * M, 6.2, fill=BAR)
        self.text(M + 2.0, self.y + 4.5, txt, 3.7, bold=True)
        self.y += 6.8

    def logo(self, x, y, width):
        _, _, inner = pi.logo_inner()
        ix, iy, iw, ih = pi.logo_ink()
        k = width / iw
        self.add('<g transform="translate(%.2f %.2f) scale(%.5f) translate(%.2f %.2f)">%s</g>' % (x, y, k, -ix, -iy, inner))
        return ih * k


def title(p, txt):
    h = p.logo(M, M, 52.0)
    p.text(W - M, M + h / 2.0 + 1.8, txt, 5.0, bold=True, anchor="end")
    p.y = M + h + 1.0


def steps(p, items):
    for n, (head, body) in enumerate(items, 1):
        p.y += 0.6
        p.text(M + 0.5, p.y + 4.9, "%d" % n, 5.4, bold=True)
        p.para(head, x=M + 7, size=3.9, bold=True, width=W - 2 * M - 7, gap=0.0)
        p.para(body, x=M + 7, size=3.55, width=W - 2 * M - 7, gap=1.3)


def side_1():
    p = Page()
    title(p, "Quick start")

    # first use
    top = p.y + 1.0
    p.y = top + 1.0
    p.para("FIRST USE", x=M + 3, size=3.6, bold=True, width=W - 2 * M - 6, gap=0.3)
    p.para("Default WiFi passphrase:  ocean-intelligence-for-everyone", x=M + 3, size=3.4, width=W - 2 * M - 6, gap=0.3)
    p.para("Change it: Config page, WiFi settings. Then set the clock: Config page, Set the instrument clock from this device.",
           x=M + 3, size=3.4, width=W - 2 * M - 6, gap=0.8)
    p.y += 6.0
    for label, x, w in (("Network name:  CANARY-", M + 3, 65.0), ("My passphrase:", M + 3, W - 2 * M - 6)):
        p.text(x, p.y, label, 3.2, bold=True)
        p.rect(x + (45.0 if label.startswith("Net") else 31.0), p.y - 4.8, w - (45.0 if label.startswith("Net") else 31.0), 6.8, stroke=INK, sw=0.3)
        p.y += 9.0
    p.rect(M, top, W - 2 * M, p.y - top - 4.0, stroke=INK, sw=0.8)
    p.y -= 3.0

    p.heading("USING THE INSTRUMENT")
    steps(p, [
        ("Switch on", "Touch the magnet to the ON / OFF ring on the camera housing, then take it away. Ready in about 30 seconds."),
        ("Connect", "Put the instrument on the powered dock (WiFi works only there). Join the CANARY-XXXX network and open  http://192.168.4.1/  in a browser. If the phone reports no internet, stay connected."),
        ("Set up sampling", "Config page: choose the sampling rate. To deploy, turn on Sampling at boot. To sample now, press Start sampling on the Status page."),
        ("Deploy", "Switch off, take off the dock, switch on. Green LED 2 blinks while starting, then is lit (or flashes once per frame): sampling has started."),
        ("Switch off", "Touch the magnet to the ring and take it away. Do not hold it there: about 8 seconds cuts the power."),
        ("Get the data", "On the dock, open the Data page and download. For large amounts use SFTP: 192.168.4.1, user canary-data, folder /data, password: the default passphrase above."),
    ])
    return p


def side_2():
    p = Page()
    title(p, "Safety and care")

    p.y += 3.0
    top = p.y
    pi.triangle(p, M + 15.0, top + 17.0, side=24.0)
    p.y = top
    p.para("CLASS 3B LASER", x=M + 33, size=5.0, bold=True, width=W - 2 * M - 35, gap=1.0)
    p.para("The beam crosses the open gap between the two windows. Do not look into the beam or put reflective objects in it. Do not open the laser housing while the instrument is on. Keep it switched off during any change of sample volume size, where the housings may be separated.",
           x=M + 33, size=3.8, width=W - 2 * M - 35)
    bottom = max(p.y, top + 30.0) + 2.0
    p.rect(M, top - 2.0, W - 2 * M, bottom - top + 2.0, stroke=INK, sw=1.0)
    p.y = bottom + 1.0

    p.heading("MAXIMUM DEPTH 100 m")

    p.heading("BEFORE EACH USE")
    for item in ("Desiccant in both housings is blue (red means moist).", "Both windows are clean (gently clean with a non-abrasive cloth).",
                 "Housings are closed; vent and pressure relief valve are in.", "Battery is charged."):
        p.rect(M + 0.5, p.y + 1.9, 3.6, 3.6, stroke=INK, sw=0.35, rx=0.2)      # empty box, level with the first line of text
        p.para(item, x=M + 7, width=W - 2 * M - 7)
    p.heading("AFTER USE")
    p.para("Rinse in fresh water and dry. Never open a wet housing.")

    p.heading("CHARGING")
    p.para("Place on the powered dock. It charges fastest when switched off. Keep out of hot sun: the battery charges only up to 45 °C. Keep the dock dry.")
    p.para("WARNING: lithium battery, risk of fire. Do not charge if the battery is damaged or swollen, or if a housing has leaked.", bold=True)

    p.heading("LIGHTS (green, numbered on the camera housing)")
    for ln in ("1  heartbeat: the system is running", "2  camera: see Deploy", "3  WiFi: lit when up, fast blink when a device is connected",
               "4  warning: slow blink, battery low; fast blink, fault; lit, shutting down"):
        p.para(ln, gap=0.4)

    p.text(W / 2.0, H - M, "Full guide and design files:  github.com/nimmo-smith-technologies/CANARY", 3.0, anchor="middle")
    return p


def sheet(left, right):
    """The A4 sheet: the two panels side by side, with a short fold mark at the top and bottom of the centre line."""
    panels = "".join('<g transform="translate(%.2f 0)">\n%s\n</g>\n' % (x, "\n".join(p.parts)) for x, p in ((0.0, left), (SHEET_W - W, right)))
    marks = "".join('<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="%s" stroke-width="0.2"/>\n' % (SHEET_W / 2, y, SHEET_W / 2, y + 4, INK)
                    for y in (0.0, H - 4))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g">\n<rect width="%g" height="%g" fill="#fff"/>\n%s%s</svg>\n'
            % (SHEET_W, H, SHEET_W, H, SHEET_W, H, panels, marks))


def main():
    out = os.path.join(HERE, "exports")
    os.makedirs(out, exist_ok=True)
    pages = side_1(), side_2()
    svg, card = (os.path.join(out, "quick_start_card" + ext) for ext in (".svg", ".pdf"))
    open(svg, "w").write(sheet(*pages))
    subprocess.run(pi.inkscape_cmd() + ["--export-type=pdf", "--export-filename=" + card, svg], check=True)
    for n, page in enumerate(pages, 1):
        print("panel %d: content ends %.0f mm down a %.0f mm page" % (n, page.y, H))
    print("written", card)


if __name__ == "__main__":
    main()
