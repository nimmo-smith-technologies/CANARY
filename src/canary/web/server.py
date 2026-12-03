"""
SPDX-License-Identifier: GPL-3.0-or-later
SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited

The CANARY web interface (issue #27): the status, preview, data, config and collimation pages. The status page shows the
instrument's state and sets its clock; the preview page takes a triggered image and reconstructs it, or a recorded
frame, one plane at a time (issue #40); the data page lists, downloads and deletes recorded runs. Python standard
library only (the board has no internet to install anything from), apart from the preview, which imports numpy and
scipy the first time it is used (see preview.py); the pages are plain HTML, CSS and JavaScript.

    python3 server.py                 # listens on 0.0.0.0:8080
    python3 server.py --port 8000

Endpoints:
    GET  /                       the status page (and /app.js, /style.css, /common.js)
    GET  /data                   the data page: runs, downloads, deletion (and /data.js)
    GET  /config                 the configuration page: WiFi name and passphrase (and /config.js)
    GET  /preview                the reconstruction preview page (and /preview.js, the viewer, /preview-live.js, the instrument-only live camera part, and /preview.css)
    GET  /api/preview/info       JSON: whether the preview can run, its default settings, the latest capture
    GET  /api/preview/frame      JSON: ?run=NAME[&index=N] the number of frames in a run and the name of frame N
    GET  /api/preview/plane.png  the image of one plane (see preview.py for the query; 409 while the camera is in use); a stored frame's external
                                 pressure and temperature are in the X-Pressure-Dbar and X-Temperature-C headers when it has them; with bgmode=fixed|local (and
                                 bgn, bgstat) the frame is corrected by a background made from frames of its own run, described in X-Background (and X-Background-Warn)
    GET  /api/preview/live/status  JSON: the live camera's state, frame rate and background statistics (?cid=)
    POST /api/preview/live/start|stop|background|record|auto  the live camera for the connection {"cid": ...} (start takes "laser": true to pulse the laser; background takes
                                 "action": record or clear; record takes "action": start or stop (and for start "keep_every": N, to write one frame in N), to write the frames to a new run of the data store, with the
                                 acquisition's metadata, while the camera runs; auto takes "action": start or stop and, for start, "area_pct" (0.5 to 50) and "frames" (1 to 100): while armed, a
                                 large dark object entering the view records a run to the data store, of at least that many frames and while it stays in shot); needs X-CANARY: 1; 409 if another connection has it
    GET  /collimate              the collimation page (and /collimate.js, /collimate.css): measures the slit target's pitch at two or more positions with the laser
                                 on and reports how well the beam is collimated and how to turn the collimator's screws (issue #5; collimate.py, collimation.py)
    GET  /api/collimate/preview.png the live preview's latest frame (stretched, at half size; the page polls it while the preview runs)
    GET  /api/collimate/info|status  JSON: the target positions and constants; the measurement in progress, the measurements, the report and the rounds so far
    POST /api/collimate/preview-start|preview-stop  start the camera with the laser as a live preview for the alignment check (409 if the camera is in use), or stop it;
                                 a measurement needs the preview running and stops it when its frames are taken
    POST /api/collimate/measure  {"spacing": 3 to 7, "label": "0A", "frames": n} start a measurement (laser on for about 15 s; 409 if the camera is in use);
                                 /cancel, /new-round (the screws were turned: keep the nearest position), /reset, /save ({"note"}: the report as JSON in
                                 /var/lib/canary/collimation); all need X-CANARY: 1
    GET  /api/collimate/reports/NAME.json  a saved report
    GET  /offset                 the offset page (and /offset.js): the slit target on the camera window and on the laser window, with the laser on, and the offset fitted
                                 from the two patterns (offset.py, offset_fit.py); the result is kept with POST /api/offset/apply and written into every image as offset_mm
    GET  /api/offset/info|status|preview.png   JSON like the collimation page's; the live preview's latest frame
    GET  /api/offset/reports/NAME.json  a saved offset report (the page opens it, or a downloaded copy, without the camera)
    POST /api/offset/preview-start|preview-stop|measure ({"position": "camera" or "laser", "frames": n})|cancel|reset|apply ({"note"}: keep the offset on the
                                 instrument and write a report to /var/lib/canary/collimation)|clear (forget the saved offset); all need X-CANARY: 1
    GET  /api/branding           JSON: title, notice, which logo is in use
    GET  /api/runs               JSON: the data store's runs (frames, size, times) and whether downloads are paused
    GET  /download/<run>.zip     a run as a zip, compressed while it is sent; ?from=N&to=M limits the frames
    GET  /files/<run>/<name>     one frame or events.log, with Range support (resumable)
    GET  /api/runs/dates         JSON: the UTC dates on which runs started, oldest first, with the number of runs
    POST /api/runs/delete-between  {"from": "YYYY-MM-DD", "to": "YYYY-MM-DD", "dry_run": bool}: delete every run that started from the first date to the end of the second (UTC), or only
                                 count them (dry_run); needs X-CANARY: 1; 409 while the camera is in use (not for a dry run)
    DELETE /api/runs/<run>       delete a run (frames and events log only; needs X-CANARY: 1;
                                 409 while the camera is in use, 409 if the folder holds anything else)
                                 (both downloads answer 409 while the camera is in use, so frames are not dropped)
    GET  /logo.svg, /favicon.svg the logo and icon (see branding.py; 404 if there are none)
    GET  /apple-touch-icon.png   the icon for a phone's home screen (also /apple-touch-icon-precomposed.png; 404 if there is none)
    GET  /api/status             JSON: system, battery, sensors, acquisition, WiFi
    POST /api/capture            take an image; JSON metadata (409 if the camera is in use);
                                 needs the header X-CANARY: 1 (keeps other sites from triggering it)
    POST /api/clock              set the system clock and RTC (UTC) from {"unix_time": seconds};
                                 needs X-CANARY: 1; 409 while the camera is in use
    POST /api/acquisition/start  start sampling as the canary-acquisition@ service, at {"rate_hz": 5, 1, 0.5 or 0.1} or, with no rate, the
                                 saved sampling rate;
                                 needs X-CANARY: 1; 409 if the camera is in use, 503 if the service is not installed
    POST /api/acquisition/stop   stop it (frames already written are kept); needs X-CANARY: 1
    GET  /api/optics             JSON: the saved laser current, laser pulse width and gain, their defaults and limits
    GET  /api/thermal            JSON: the temperature limit's settings (stop and resume temperature, battery voltages), defaults and limits
    POST /api/thermal            save them ({"STOP_C", "RESUME_C", "APPLY_BELOW_MV", "RELEASE_ABOVE_MV"}); the guard reads them at its next poll
    POST /api/optics             save them ({"laser_duty": %, "laser_pulse_us": us, "gain": n}); they apply from the next start of sampling
                                 or of the live camera; needs X-CANARY: 1
    POST /api/sampling           save the sampling rate ({"rate_hz": 5, 1, 0.5 or 0.1}), used by Start sampling and sampling at boot; needs X-CANARY: 1
    POST /api/aux                save the auxiliary data written into every image's metadata ({"station_id": text, "note": text}); applies from the
                                 next start of sampling; needs X-CANARY: 1
    POST /api/autostart          save sampling at boot ({"enabled": true|false}, at the saved sampling rate); needs X-CANARY: 1
    POST /api/wifi               change the WiFi name and/or passphrase ({"ssid", "passphrase", "repeat"}); the access point
                                 restarts and every client is disconnected; needs X-CANARY: 1; 503 if not set up (src/wifi)
    POST /api/shutdown           stop the live camera and power the instrument off a moment later; needs X-CANARY: 1 and
                                 {"confirm": "shutdown"} (400 without it, 503 if the board may not be powered off from here)
    GET  /api/capture/latest.png the most recent captured image
    GET  /api/capture/latest.json  its metadata

There is no login: the WiFi passphrase is the only protection, so anything here that cannot be undone from the
page (deleting a run, shutting the instrument down) needs the X-CANARY header and a deliberate confirmation on the
page, and the shutdown also the typed word.
"""
import argparse
import json
import os
import re
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import datastore  # noqa: E402
import optics  # noqa: E402
from camera_lock import CameraBusy  # noqa: E402
from clock import ClockError  # noqa: E402
from web import downloads, live, preview  # noqa: E402
from web.app import (AcquisitionError, AcquisitionNotInstalled, ShutdownInProgress, ShutdownRefused, ThermalBlocked,  # noqa: E402
                     WifiChangeRefused)
from web.capture import CaptureError  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/common.js": ("common.js", "text/javascript; charset=utf-8"),
          "/data": ("data.html", "text/html; charset=utf-8"),
          "/data.js": ("data.js", "text/javascript; charset=utf-8"),
          "/config": ("config.html", "text/html; charset=utf-8"),
          "/config.js": ("config.js", "text/javascript; charset=utf-8"),
          "/preview": ("preview.html", "text/html; charset=utf-8"),
          "/preview.js": ("preview.js", "text/javascript; charset=utf-8"),
          "/preview-live.js": ("preview-live.js", "text/javascript; charset=utf-8"),
          "/preview.css": ("preview.css", "text/css; charset=utf-8"),
          "/collimate": ("collimate.html", "text/html; charset=utf-8"),
          "/collimate.js": ("collimate.js", "text/javascript; charset=utf-8"),
          "/collimate.css": ("collimate.css", "text/css; charset=utf-8"),
          "/offset": ("offset.html", "text/html; charset=utf-8"),
          "/offset.js": ("offset.js", "text/javascript; charset=utf-8")}


_IP_RE = re.compile(r"^[0-9a-fA-F:.]{2,45}$")


def make_handler(app, static_dir=STATIC_DIR, quiet=False):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CANARY"
        protocol_version = "HTTP/1.1"

        def address_string(self):
            """The client's address. Behind nginx every connection comes from 127.0.0.1, so the address
            nginx passes in X-Forwarded-For is used, but only when the connection is from this machine
            (anyone else could write that header) and only if it looks like an address."""
            peer = self.client_address[0]
            fwd = self.headers.get("X-Forwarded-For", "").split(",")[0].strip() if self.headers else ""
            if peer in ("127.0.0.1", "::1") and _IP_RE.match(fwd):
                return fwd
            return peer

        def log_message(self, fmt, *args):
            if not quiet:
                sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

        def log_request(self, code="-", size="-"):
            # routine successful GETs (the page polls every few seconds) would fill the journal
            if self.command == "GET" and str(code) in ("200", "206", "304"):
                return
            super().log_request(code, size)

        def _send(self, code, body, ctype, cache="no-store", sandbox=False, headers=()):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            for name, value in headers:
                self.send_header(name, value)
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
            if path.startswith("/api/preview/"):
                return self._preview(path, urlsplit(self.path).query)
            if path.startswith("/api/collimate/"):
                return self._collimate_get(path)
            if path.startswith("/api/offset/"):
                return self._offset_get(path)
            if path == "/api/optics":
                return self._json(200, {"ok": True, "optics": app.optics_settings(), "defaults": optics.DEFAULTS,
                                        "limits": {k: list(v) for k, v in optics.LIMITS.items()}})
            if path == "/api/thermal":
                return self._json(200, dict(app.thermal_settings(), ok=True))
            if path == "/api/runs/dates":
                try:
                    return self._json(200, {"ok": True, "dates": app.run_dates()})
                except Exception as exc:
                    return self._json(500, {"ok": False, "error": str(exc)})
            if path == "/api/runs":
                try:
                    return self._json(200, app.runs())
                except Exception as exc:
                    return self._json(500, {"ok": False, "error": str(exc)})
            if path.startswith("/download/") and path.endswith(".zip"):
                return self._download_zip(unquote(path[len("/download/"):-len(".zip")]), urlsplit(self.path).query)
            if path.startswith("/files/"):
                return self._send_file(unquote(path[len("/files/"):]))
            if path in ("/logo.svg", "/favicon.svg"):
                body = app.branding.logo() if path == "/logo.svg" else app.branding.favicon()
                if body is None:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._send(200, body, "image/svg+xml", cache="no-cache", sandbox=True)
            if path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
                body = app.branding.touch_icon()
                if body is None:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._send(200, body, "image/png", cache="no-cache")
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

        def _preview(self, path, query):
            q = {k: v[0] for k, v in parse_qs(query).items()}
            pv = app.preview
            try:
                if path == "/api/preview/info":
                    return self._json(200, pv.info(q.get("cid")))
                if path == "/api/preview/live/status":
                    return self._json(200, app.live.status(q.get("cid")))
                if path == "/api/preview/frame":
                    return self._json(200, pv.frame_info(q.get("run", ""), q.get("index")))
                if path == "/api/preview/plane.png":
                    body, d = pv.render(q)
                    return self._send(200, body, "image/png", headers=[
                        ("Server-Timing", "recon;dur=%.1f, scale;dur=%.1f, png;dur=%.1f" % (d["recon"] * 1e3, d["scale"] * 1e3, d["png"] * 1e3)),
                        ("X-Lo", "%.6g" % d["lo"]), ("X-Hi", "%.6g" % d["hi"]), ("X-Cache", d["cache"]), ("X-Source", d["source"]),
                        ("X-View", d["view"]), ("X-Frame", str(d["frame"]))]
                        + [(h, "%.6g" % d["sensors"][k]) for h, k in (("X-Pressure-Dbar", "pressure_dbar"), ("X-Temperature-C", "temperature_c")) if k in d["sensors"]]
                        + ([("X-Background", d["background"]["text"])] + ([("X-Background-Warn", "; ".join(d["background"]["warn"]))] if d["background"]["warn"] else [])
                           if d.get("background") else []))
                return self._json(404, {"ok": False, "error": "not found"})
            except preview.Superseded:
                return self._json(409, {"ok": False, "superseded": True})
            except live.LiveBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc), "taken": True})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except preview.PreviewUnavailable as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except FileNotFoundError as exc:
                return self._json(404, {"ok": False, "error": str(exc) or "not found"})
            except ValueError as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the preview failed: {}".format(exc)})

        def _collimate_get(self, path):
            cl = app.collimate
            try:
                if path == "/api/collimate/info":
                    return self._json(200, cl.info())
                if path == "/api/collimate/status":
                    return self._json(200, cl.status())
                if path == "/api/collimate/preview.png":
                    png = cl.preview_png
                    if png is None:
                        return self._json(404, {"ok": False, "error": "no preview frame yet"})
                    return self._send(200, png, "image/png")
                if path.startswith("/api/collimate/reports/"):
                    body = Path(cl.report_path(unquote(path[len("/api/collimate/reports/"):]))).read_bytes()
                    return self._send(200, body, "application/json", headers=[("Content-Disposition", 'attachment; filename="{}"'.format(unquote(path.rsplit("/", 1)[1])))])
                return self._json(404, {"ok": False, "error": "not found"})
            except FileNotFoundError:
                return self._json(404, {"ok": False, "error": "no such report"})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the collimation service failed: {}".format(exc)})

        def _collimate_post(self, action, body):
            """Start a measurement, cancel it, start a new round, reset, or save the report."""
            cl = app.collimate
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the request must be an object")
                if action == "measure":
                    cl.measure(req.get("spacing"), req.get("label"), req.get("frames"))
                elif action == "preview-start":
                    cl.preview_start()
                elif action == "preview-stop":
                    cl.preview_stop()
                elif action == "cancel":
                    cl.cancel()
                elif action == "new-round":
                    cl.new_round()
                elif action == "reset":
                    cl.reset()
                elif action == "save":
                    name = cl.save(req.get("note", ""))
                    app.log("collimation report {} saved for {}".format(name, self.address_string()))
                    return self._json(200, {"ok": True, "name": name, "reports": cl.reports()})
                else:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._json(200, {"ok": True, "status": cl.status()})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except preview.PreviewUnavailable as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the report could not be saved: {}".format(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the collimation service failed: {}".format(exc)})

        def _offset_get(self, path):
            of = app.offset
            try:
                if path == "/api/offset/info":
                    return self._json(200, of.info())
                if path == "/api/offset/status":
                    return self._json(200, of.status())
                if path == "/api/offset/preview.png":
                    png = of.preview_png
                    if png is None:
                        return self._json(404, {"ok": False, "error": "no preview frame yet"})
                    return self._send(200, png, "image/png")
                if path.startswith("/api/offset/reports/"):
                    name = unquote(path[len("/api/offset/reports/"):])
                    body = Path(of.report_path(name)).read_bytes()
                    return self._send(200, body, "application/json", headers=[("Content-Disposition", 'attachment; filename="{}"'.format(name))])
                return self._json(404, {"ok": False, "error": "not found"})
            except FileNotFoundError:
                return self._json(404, {"ok": False, "error": "no such report"})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the offset service failed: {}".format(exc)})

        def _offset_post(self, action, body):
            """Start the live preview or a measurement, cancel, start again, keep the result or forget the saved offset."""
            of = app.offset
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the request must be an object")
                if action == "measure":
                    of.measure(req.get("position"), req.get("frames"))
                elif action == "preview-start":
                    of.preview_start()
                elif action == "preview-stop":
                    of.preview_stop()
                elif action == "cancel":
                    of.cancel()
                elif action == "reset":
                    of.reset()
                elif action == "apply":
                    rec, name = of.apply(req.get("note", ""))
                    app.log("offset {} mm saved by {} (report {})".format(rec["offset_mm"], self.address_string(), name))
                    return self._json(200, {"ok": True, "offset": rec, "name": name, "status": of.status()})
                elif action == "clear":
                    of.clear_saved()
                    app.log("saved offset cleared by {}".format(self.address_string()))
                else:
                    return self._json(404, {"ok": False, "error": "not found"})
                return self._json(200, {"ok": True, "status": of.status()})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except preview.PreviewUnavailable as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the result could not be saved: {}".format(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the offset service failed: {}".format(exc)})

        def do_DELETE(self):
            path = urlsplit(self.path).path
            if not path.startswith("/api/runs/"):
                return self._json(404, {"ok": False, "error": "not found"})
            if self.headers.get("X-CANARY") != "1":
                return self._json(403, {"ok": False, "error": "missing X-CANARY header"})
            run = unquote(path[len("/api/runs/"):])
            try:
                result = app.delete_run(run, source=self.address_string())
            except FileNotFoundError:
                return self._json(404, {"ok": False, "error": "no such run"})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except datastore.NotDataError as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "delete failed: {}".format(exc)})
            return self._json(200, {"ok": True, "deleted": result})

        def do_POST(self):
            path = urlsplit(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(length, 4096)) if length else b""
            if length > 4096:
                self.close_connection = True
            if path not in ("/api/capture", "/api/clock", "/api/shutdown", "/api/wifi", "/api/autostart", "/api/optics", "/api/thermal", "/api/sampling", "/api/aux", "/api/runs/delete-between", "/api/acquisition/start", "/api/acquisition/stop", "/api/preview/live/start", "/api/preview/live/stop",
                            "/api/preview/live/background", "/api/preview/live/record", "/api/preview/live/auto") and not path.startswith(("/api/collimate/", "/api/offset/")):
                return self._json(404, {"ok": False, "error": "not found"})
            if self.headers.get("X-CANARY") != "1":
                # a page on another site cannot add this header without a CORS preflight, which is refused
                return self._json(403, {"ok": False, "error": "missing X-CANARY header"})
            if path == "/api/clock":
                return self._set_clock(body)
            if path == "/api/shutdown":
                return self._shutdown(body)
            if path == "/api/wifi":
                return self._wifi(body)
            if path == "/api/autostart":
                return self._autostart(body)
            if path == "/api/optics":
                return self._optics(body)
            if path == "/api/thermal":
                return self._thermal(body)
            if path == "/api/sampling":
                return self._sampling(body)
            if path == "/api/aux":
                return self._aux(body)
            if path == "/api/runs/delete-between":
                return self._delete_between(body)
            if path.startswith("/api/acquisition/"):
                return self._acquisition(path.rsplit("/", 1)[1], body)
            if path.startswith("/api/preview/live/"):
                return self._live(path.rsplit("/", 1)[1], body)
            if path.startswith("/api/collimate/"):
                return self._collimate_post(path.rsplit("/", 1)[1], body)
            if path.startswith("/api/offset/"):
                return self._offset_post(path.rsplit("/", 1)[1], body)
            try:
                meta = app.capture()
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except CaptureError as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "capture failed: {}".format(exc)})
            return self._json(200, {"ok": True, "meta": meta})

        def _optics(self, body):
            """Save the laser current, laser pulse width and gain (they apply from the next start)."""
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the settings must be an object")
                saved = app.set_optics(req, self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the settings could not be saved: {}".format(exc)})
            return self._json(200, {"ok": True, "optics": saved})

        def _thermal(self, body):
            """Save the temperature limit's settings (the guard reads them at its next poll)."""
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the settings must be an object")
                app.set_thermal(req, self.address_string())
                saved = app.thermal_settings()
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the settings could not be saved: {}".format(exc)})
            return self._json(200, dict(saved, ok=True))

        def _delete_between(self, body):
            """Delete the runs that started from one date to the end of another (or count them)."""
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the request must be an object")
                result = app.delete_runs_between(req.get("from"), req.get("to"), req.get("dry_run") is True, self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "delete failed: {}".format(exc)})
            return self._json(200, dict(result, ok=True))

        def _sampling(self, body):
            """Save the sampling rate (used by Start sampling and by sampling at boot)."""
            try:
                req = json.loads(body.decode() or "{}")
                rate = app.set_sampling_rate(req.get("rate_hz"), self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError, AttributeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the setting could not be saved: {}".format(exc)})
            return self._json(200, {"ok": True, "rate_hz": rate})

        def _aux(self, body):
            """Save the auxiliary data written into every image's metadata (station ID, note)."""
            try:
                req = json.loads(body.decode() or "{}")
                if not isinstance(req, dict):
                    raise ValueError("the data must be an object")
                saved = app.set_aux(req, self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the data could not be saved: {}".format(exc)})
            return self._json(200, {"ok": True, "aux": saved})

        def _autostart(self, body):
            """Save whether sampling starts by itself after a boot (at the saved sampling rate)."""
            try:
                req = json.loads(body.decode() or "{}")
                app.set_autostart(req.get("enabled"), self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError, AttributeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                return self._json(503, {"ok": False, "error": "the setting could not be saved: {}".format(exc)})
            return self._json(200, {"ok": True, "autostart": app.autostart_status()})

        def _wifi(self, body):
            """Change the WiFi name and/or passphrase (the root helper applies it and restarts the access point)."""
            try:
                req = json.loads(body.decode() or "{}")
                app.change_wifi(req.get("ssid"), req.get("passphrase"), req.get("repeat"), self.address_string())
            except (ValueError, TypeError, UnicodeDecodeError, AttributeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except WifiChangeRefused as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            return self._json(200, {"ok": True, "message": "The WiFi is restarting with the new settings."})

        def _acquisition(self, action, body):
            """Start sampling at one of the selectable rates, or stop it (the acquisition service, src/acquisition)."""
            try:
                if action == "start":
                    req = json.loads(body.decode() or "{}")
                    app.start_acquisition(req.get("rate_hz"), self.address_string())
                    return self._json(200, {"ok": True, "message": "Sampling is starting."})
                stopped = app.stop_acquisition(self.address_string())
                return self._json(200, {"ok": True, "message": "Sampling stopped." if stopped else "Sampling was not running as a service."})
            except (CameraBusy, ThermalBlocked) as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except (AcquisitionNotInstalled, AcquisitionError) as exc:
                return self._json(503, {"ok": False, "error": str(exc)})

        def _shutdown(self, body):
            """Power the instrument off, for a request that carries the typed confirmation."""
            try:
                req = json.loads(body.decode() or "{}")
                app.shutdown(req.get("confirm", ""), self.address_string())
            except (ValueError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except ShutdownRefused as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except ShutdownInProgress as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            return self._json(200, {"ok": True, "message": "The instrument is shutting down."})

        def _live(self, action, body):
            """Start or stop the live camera, or control its background, for the connection named in the body."""
            try:
                req = json.loads(body.decode() or "{}")
                cid = str(req.get("cid", ""))
                if action == "start":
                    app.live.start(cid, laser=req.get("laser") is True)
                elif action == "stop":
                    app.live.stop(cid)
                elif action == "background":
                    app.live.background_action(cid, str(req.get("action", "")))
                elif action == "record":
                    app.live.record(cid, str(req.get("action", "")), req.get("keep_every", 1))
                elif action == "auto":
                    app.live.auto_save(cid, str(req.get("action", "")), req.get("area_pct", 3.0), req.get("frames", 10))
                return self._json(200, {"ok": True, "live": app.live.status(cid)})
            except live.LiveBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc), "taken": True})
            except CameraBusy as exc:
                return self._json(409, {"ok": False, "error": str(exc)})
            except preview.PreviewUnavailable as exc:
                return self._json(503, {"ok": False, "error": str(exc)})
            except (ValueError, UnicodeDecodeError) as exc:
                return self._json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": "the live camera failed: {}".format(exc)})

        def _paused(self):
            busy = app.acquiring()
            if busy:
                self._json(409, {"ok": False, "error": "downloads are paused while the camera is in use by {}, "
                                                       "so that frames are not dropped".format(busy)})
            return bool(busy)

        def _download_zip(self, run, query):
            q = parse_qs(query)
            try:
                first = int(q["from"][0]) if "from" in q else None
                last = int(q["to"][0]) if "to" in q else None
            except ValueError:
                return self._json(400, {"ok": False, "error": "from and to must be frame numbers"})
            try:
                paths = datastore.run_files(app.data_root, run, first, last)
            except FileNotFoundError:
                return self._json(404, {"ok": False, "error": "no such run"})
            if self._paused():
                return
            suffix = "" if first is None and last is None else "_frames-{}-{}".format(
                "" if first is None else first, "" if last is None else last)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="{}{}.zip"'.format(run, suffix))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Accel-Buffering", "no")  # nginx: send as it is produced, do not buffer to disk
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            sent = [0]

            def write(data):
                sent[0] += len(data)
                self.wfile.write(data)

            try:
                downloads.stream_zip(write, run, paths)
                app.log("download of {} ({} files, {:.1f} MB sent) to {}".format(
                    run, len(paths), sent[0] / 1e6, self.address_string()))
            except (BrokenPipeError, ConnectionResetError):
                app.log("download of {} to {} stopped by the client after {:.1f} MB".format(
                    run, self.address_string(), sent[0] / 1e6))

        def _send_file(self, rest):
            run, _, name = rest.partition("/")
            try:
                path = datastore.run_file(app.data_root, run, name)
            except FileNotFoundError:
                return self._json(404, {"ok": False, "error": "no such file"})
            if self._paused():
                return
            size = path.stat().st_size
            rng = downloads.parse_range(self.headers.get("Range"), size)
            if rng == "invalid":
                self.send_response(416)
                self.send_header("Content-Range", "bytes */{}".format(size))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = rng if rng else (0, size - 1)
            self.send_response(206 if rng else 200)
            self.send_header("Content-Type", "text/plain; charset=utf-8" if name == datastore.EVENTS_NAME
                             else "image/tiff")
            self.send_header("Content-Length", str(end - start + 1 if size else 0))
            self.send_header("Accept-Ranges", "bytes")
            if rng:
                self.send_header("Content-Range", "bytes {}-{}/{}".format(start, end, size))
            self.send_header("Content-Disposition", 'attachment; filename="{}"'.format(name))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                if size:
                    downloads.send_range(self.wfile.write, path, start, end)
            except (BrokenPipeError, ConnectionResetError):
                pass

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
    from web.status import RtcTempReader, StatusCollector
    from thermal import ThermalGuard

    from web.branding import Branding

    sensors = None if args.no_sensors else SensorReader(args.i2c_bus)
    defaults = {k: v for k, v in (("pixel_um", args.preview_pixel_um), ("wavelength_nm", args.preview_wavelength_nm),
                                  ("n", args.preview_n), ("offset_mm", args.preview_offset_mm)) if v is not None}
    rtc = RtcTempReader()
    collector = StatusCollector(sensor_reader=sensors, rtc_reader=rtc)
    guard = ThermalGuard(read_board=lambda: rtc.read()[0], read_mv=lambda: collector.battery_reader.read()[0])
    collector.thermal_guard = guard
    return WebApp(collector, FrameGrabber(sensor_reader=sensors),
                  Branding(args.branding_dir), data_root=args.data_root, preview_defaults=defaults, thermal=guard)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--i2c-bus", default="/dev/i2c-2")
    ap.add_argument("--no-sensors", action="store_true", help="do not read the sensors")
    ap.add_argument("--data-root", default=None,
                    help="the data store listed and served for download (default {})".format(datastore.DATA_ROOT))
    ap.add_argument("--branding-dir", default="/etc/canary/branding",
                    help="directory with this build's own logo.svg, favicon.svg and brand.conf")
    for name, what in (("pixel-um", "sensor pixel size, micrometres"), ("wavelength-nm", "laser wavelength, nanometres"),
                       ("n", "refractive index of the sample medium"),
                       ("offset-mm", "air-equivalent distance from the sensor to the front of the sample volume, millimetres")):
        ap.add_argument("--preview-" + name, type=float, default=None,
                        help="preview default: {} (default {:g})".format(what, preview.DEFAULTS[name.replace("-um", "_um").replace("-nm", "_nm").replace("-mm", "_mm")]))
    args = ap.parse_args()
    app = build_app(args)
    server = make_server(app, args.host, args.port)
    app.begin_autostart()
    print("CANARY web interface on http://{}:{}/".format(args.host, args.port), flush=True)
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))   # systemd stop: leave through the cleanup below
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.collimate.cancel()
        app.offset.cancel()
        app.live.shutdown()      # the camera and its triggers must not be left on
        server.server_close()


if __name__ == "__main__":
    main()
