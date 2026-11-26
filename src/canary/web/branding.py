"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

What the web interface shows as its identity: a logo, an icon, a page title and a
trademark notice (issue #36). The defaults are the CANARY logo and notice from
docs/branding, which deploy.sh copies to ~/canary-src/branding on the board. A
build that is not an official CANARY product replaces them by putting its own
files in /etc/canary/branding/ (see docs/branding/README.md):

    logo.svg       the logo; if present it is used instead of the CANARY logo
    favicon.svg    the page icon; with a custom logo and no favicon.svg there is no icon
    apple-touch-icon.png  the icon for a phone's home screen (a PNG of 180 x 180 pixels: iOS does not use
                   the SVG); with a custom logo and no apple-touch-icon.png there is none
    brand.conf     KEY=value lines: TITLE (the page title and the text shown when
                   there is no logo), NOTICE (the footer line; empty for none)

No CANARY artwork or wording is held in this source tree: with no files found the
page shows the title as plain text and no notice.
"""
import re
from pathlib import Path

OVERRIDE_DIR = "/etc/canary/branding"
DEFAULT_TITLE = "CANARY"
DEFAULT_LOGO = "canary-logo.svg"
DEFAULT_NOTICE = "notice.txt"
TOUCH_ICON = "apple-touch-icon.png"
_MARK = re.compile(r'<svg x="30"[^>]*>(.*?)</svg>', re.S)


def default_dirs():
    """Where the default branding files are looked for: the deployed tree on the board,
    then docs/branding in a repository checkout."""
    here = Path(__file__).resolve()
    return [here.parents[2] / "branding", here.parents[3] / "docs" / "branding"]


def read_conf(path):
    """KEY=value lines (comments with #, blank lines ignored) as a dict; {} if unreadable."""
    out = {}
    try:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                out[key.strip()] = val.strip()
    except OSError:
        pass
    return out


def favicon_from_logo(svg_text):
    """The icon: the CANARY mark from the logo artwork on a white rounded square, or None
    if the artwork does not have the expected structure."""
    m = _MARK.search(svg_text)
    if not m:
        return None
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">\n'
            '  <rect width="64" height="64" rx="12" fill="#ffffff"/>' + m.group(1) + '</svg>\n').encode()


class Branding:
    def __init__(self, override_dir=OVERRIDE_DIR, default_dirs_=None):
        self.override_dir = Path(override_dir)
        self.default_dirs = [Path(d) for d in (default_dirs() if default_dirs_ is None else default_dirs_)]

    def _default_file(self, name):
        for d in self.default_dirs:
            p = d / name
            if p.is_file():
                return p
        return None

    def _read(self, path):
        try:
            return Path(path).read_bytes() if path else None
        except OSError:
            return None

    def _conf(self):
        return read_conf(self.override_dir / "brand.conf")

    def title(self):
        return self._conf().get("TITLE") or DEFAULT_TITLE

    def custom_logo(self):
        return (self.override_dir / "logo.svg").is_file()

    def logo(self):
        """Logo SVG bytes: the build's own, else the CANARY default, else None."""
        if self.custom_logo():
            return self._read(self.override_dir / "logo.svg")
        return self._read(self._default_file(DEFAULT_LOGO))

    def favicon(self):
        own = self.override_dir / "favicon.svg"
        if own.is_file():
            return self._read(own)
        if self.custom_logo():
            return None  # never derive the CANARY icon for a build with its own logo
        logo = self._read(self._default_file(DEFAULT_LOGO))
        return favicon_from_logo(logo.decode("utf-8", "replace")) if logo else None

    def touch_icon(self):
        """PNG bytes of the home-screen icon: the build's own, else the CANARY default (not for a build with its own logo), else None."""
        own = self.override_dir / TOUCH_ICON
        if own.is_file():
            return self._read(own)
        if self.custom_logo():
            return None
        return self._read(self._default_file(TOUCH_ICON))

    def notice(self):
        conf = self._conf()
        if "NOTICE" in conf:
            return conf["NOTICE"]
        text = self._read(self._default_file(DEFAULT_NOTICE))
        if not text:
            return ""
        lines = [l.strip() for l in text.decode("utf-8", "replace").splitlines()]
        return " ".join(l for l in lines if l and not l.startswith("#"))

    def describe(self):
        return {"title": self.title(), "notice": self.notice(),
                "logo": "custom" if self.custom_logo() else ("default" if self.logo() else None),
                "favicon": self.favicon() is not None, "touch_icon": self.touch_icon() is not None}
