"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The CANARY web interface (issue #27): status, and a button that takes one
triggered image and shows it. Python standard library only (the board has no
internet to install anything from); the page is plain HTML, CSS and JavaScript.

    python3 server.py                 # listens on 0.0.0.0:8080
    python3 server.py --port 8000

Endpoints:
    GET  /                       the page (and /app.js, /style.css)
    GET  /api/branding           JSON: title, notice, which logo is in use
    GET  /logo.svg, /favicon.svg the logo and icon (see branding.py; 404 if there are none)
    GET  /api/status             JSON: system, battery, sensors, acquisition, WiFi
    POST /api/capture            take an image; JSON metadata (409 if the camera is in use);
                                 needs the header X-CANARY: 1 (keeps other sites from triggering it)
    POST /api/clock              set the system clock and RTC (UTC) from {"unix_time": seconds};
                                 needs X-CANARY: 1; 409 while the camera is in use
    GET  /api/capture/latest.png the most recent captured image
    GET  /api/capture/latest.json  its metadata

There is no login: the WiFi passphrase is the only protection, so nothing here
may do anything that cannot be undone from the page.
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from camera_lock import CameraBusy  # noqa: E402
from clock import ClockError  # noqa: E402
from web.capture import CaptureError  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}


def make_handler(app, static_dir=STATIC_DIR, quiet=False):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CANARY"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            if not quiet:
                sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

        def _send(self, code, body, ctype, cache="no-store", sandbox=False):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if sandbox:  # a replaceable SVG must not be able to run script if opened directly
                self.send_header("Content-Security-Policy", "sandbox")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in STATIC:
                name, ctype = STATIC[path]
                try:
                    body = (Path(static_dir) / name).read_bytes()
                except OSError:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._send(200, body, ctype, cache="no-cache")
            if path in ("/logo.svg", "/favicon.svg"):
                body = app.branding.logo() if path == "/logo.svg" else app.branding.favicon()
                if body is None:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._send(200, body, "image/svg+xml", cache="no-cache", sandbox=True)
            if path == "/api/branding":
                return self._json(200, app.branding.describe())
            if path == "/api/status":
                try:
                    return self._json(200, app.status())
                except Exception as exc:
                    return self._json(500, {"ok": False, "error": str(exc)})
            if path in ("/api/capture/latest.png", "/api/capture/latest.json"):
                cap = app.latest()
                if cap is None:
                    return self._json(404, {"ok": False, "error": "no image has been captured yet"})
                if path.endswith(".png"):
                    return self._send(200, cap.png, "image/png")
                return self._json(200, cap.meta)
            return self._json(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            path = urlsplit(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(length, 4096)) if length else b""
            if length > 4096:
                self.close_connection = True
            if path not in ("/api/capture", "/api/clock"):
                return self._json(404, {"ok": False, "error": "not found"})
            if self.headers.get("X-CANARY") != "1":
                # a page on another site cannot add this header without a CORS preflight, which is refused
                return self._json(403, {"ok": False, "error": "missing X-CANARY header"})
            if path == "/api/clock":
                return self._set_clock(body)
            try:
                meta = app.capture()
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except CaptureError as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "capture failed: {}".format(exc)})
            return self._json(200, {"ok": True, "meta": meta})

        def _set_clock(self, body):
            try:
                unix_time = json.loads(body.decode("utf-8"))["unix_time"]
            except (ValueError, KeyError, TypeError, AttributeError):
                return self._json(400, {"ok": False, "error": 'expected JSON like {"unix_time": 1790000000.5}'})
            try:
                result = app.set_clock(unix_time, source=self.address_string())
            except ValueError as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except ClockError as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "setting the clock failed: {}".format(exc)})
            return self._json(200, {"ok": True, "result": result})

    return Handler


def make_server(app, host="0.0.0.0", port=8080, static_dir=STATIC_DIR, quiet=False):
    server = ThreadingHTTPServer((host, port), make_handler(app, static_dir, quiet))
    server.daemon_threads = True
    return server


def build_app(args):
    from web.app import WebApp
    from web.capture import FrameGrabber
    from web.sensor_reader import SensorReader
    from web.status import StatusCollector

    from web.branding import Branding

    sensors = None if args.no_sensors else SensorReader(args.i2c_bus)
    return WebApp(StatusCollector(sensor_reader=sensors), FrameGrabber(sensor_reader=sensors),
                  Branding(args.branding_dir))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--i2c-bus", default="/dev/i2c-2")
    ap.add_argument("--no-sensors", action="store_true", help="do not read the sensors")
    ap.add_argument("--branding-dir", default="/etc/canary/branding",
                    help="directory with this build's own logo.svg, favicon.svg and brand.conf")
    args = ap.parse_args()
    server = make_server(build_app(args), args.host, args.port)
    print("CANARY web interface on http://{}:{}/".format(args.host, args.port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
