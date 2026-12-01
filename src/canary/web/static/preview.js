// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
const runAux = {};          // run name -> its refractive index, station ID and note as text (from the run list)
const runN = {};            // run name -> the refractive index its frames carry (a number), if they carry one

// The reconstruction preview page (issue #40): one hologram, one plane at a time, on request.
// One request is in flight at a time; the newest settings are sent when it comes back. While the view is
// moving (and always for the live camera) the image is asked for at low resolution (the hologram binned 2 x 2 before processing) and the
// sharp image follows once it has been still for SETTLE_MS. common.js (loaded first) has $ and brand().

const cv = $("cv");
const ctx = cv.getContext("2d");
const SETTLE_MS = 150;
const CFG_KEY = "canary.preview.cfg";
const CFG_FIELDS = { pixel_um: "pix", wavelength_nm: "wl", n: "nidx", offset_mm: "offset", zmin: "zmin", zmax: "zmax", zstep: "zstep" };
const CFG_LIMITS = { pixel_um: [0.5, 50], wavelength_nm: [200, 1500], n: [1, 2], offset_mm: [0, 1000], zmin: [-1000, 2000],
                     zmax: [-1000, 2000], zstep: [0.1, 1000] };
// this connection's id: the server drops a request once a newer one from the same connection has arrived, and the live
// camera belongs to one connection. It is kept for the tab, so a reload is the same connection.
let cid = null;
try { cid = sessionStorage.getItem("canary.preview.cid"); } catch (e) { /* none */ }
if (!cid) {
  cid = Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 6);
  try { sessionStorage.setItem("canary.preview.cid", cid); } catch (e) { /* not kept */ }
}

let info = null, W = 1280, H = 720, cfg = {};
let src = { kind: "live" };  // or { kind: "run", run, count, index }; the list has no "latest captured image" entry any more (kind "capture" is not offered)
let viewMode = "preview";  // raw (the camera's own image) or preview (the reconstruction)
let live = { active: false, owner: false, state: "stopped", frames: 0, fps: 0, background: { n: 0 } };
const view = { x: 0, y: 0, zoom: 1 };  // top-left of the visible region and the zoom, in full-size pixels
let cur = null;  // the image on screen: bitmap, region, depth, name and the request that made it
let last = { lo: 0, hi: 1 };  // the signal limits the server used for the last image
let locked = false, lim = null;
// The request number must keep rising across page loads: the server remembers the newest number seen for this connection id (kept in
// sessionStorage, so the live camera stays this tab's across pages) and drops any lower one as superseded. Starting from the clock
// instead of 0 means a page reloaded after another page (status, data) is not mistaken for an older request and shown black.
let draft = false, settleTimer = null, seq = Date.now(), busy = false, pending = false, ready = false;

const dpr = () => window.devicePixelRatio || 1;
const wait = (on) => document.documentElement.classList.toggle("wait", on);

function note(text) {
  const el = $("pvnote");
  el.textContent = text || "";
  el.hidden = !text;
}

// ---- settings kept on this device -------------------------------------------------------------------------------
function loadCfg(defaults) {
  cfg = Object.assign({}, defaults);
  try {
    const saved = JSON.parse(localStorage.getItem(CFG_KEY) || "{}");
    for (const k of Object.keys(CFG_FIELDS)) {
      const [lo, hi] = CFG_LIMITS[k];
      if (typeof saved[k] === "number" && saved[k] >= lo && saved[k] <= hi) cfg[k] = saved[k];
    }
  } catch (e) { /* defaults */ }
}
function saveCfg() { try { localStorage.setItem(CFG_KEY, JSON.stringify(cfg)); } catch (e) { /* not kept */ } }
function showCfg() { for (const [k, id] of Object.entries(CFG_FIELDS)) $(id).value = cfg[k]; }

function zrange() {
  const z = $("z");
  z.min = cfg.zmin;
  z.max = cfg.zmax;
  z.step = cfg.zstep;
}
function setZ(z) {
  $("z").value = z;
  $("zv").textContent = (+z).toFixed(2);
}

// ---- the request ------------------------------------------------------------------------------------------------
function region() {
  const w = Math.min(W, Math.round(W / view.zoom)), h = Math.min(H, Math.round(w * H / W));
  view.x = Math.max(0, Math.min(W - w, view.x));
  view.y = Math.max(0, Math.min(H - h, view.y));
  return { x: Math.round(view.x), y: Math.round(view.y), w, h };
}

function params() {
  const r = region();
  let ds = Math.max(1, Math.floor(r.w / cv.width));
  const low = viewMode === "preview" && (src.kind === "live" || draft);   // the half-size reconstruction keeps up with the live camera
  if (low) ds = Math.max(2, ds * 2);
  const q = new URLSearchParams({
    src: src.kind, view: viewMode, bg: 1, bgop: "sub", z: $("z").value, x: r.x, y: r.y, w: r.w - r.w % ds, h: r.h - r.h % ds, ds, proc: low ? 2 : 1,
    mode: locked && lim ? "static" : "auto", clip: $("clip").value, gamma: $("gamma").value, inv: $("inv").checked ? 1 : 0,
    pixel_um: cfg.pixel_um, wavelength_nm: cfg.wavelength_nm, n: cfg.n, offset_mm: cfg.offset_mm,
  });
  if (src.kind === "run") { q.set("run", src.run); q.set("index", src.index); }
  if (locked && lim) { q.set("lo", lim.lo); q.set("hi", lim.hi); }
  return { q, r, ds, low };
}

async function errorText(resp) {
  try { return (await resp.json()).error || `HTTP ${resp.status}`; } catch (e) { return `HTTP ${resp.status}`; }
}

async function render() {
  if (!ready || !cv.clientWidth) return;
  if (src.kind === "live" && !(live.owner && live.state === "running")) return;
  sizeCanvas();
  const { q, r, ds, low } = params();
  q.set("seq", ++seq);
  q.set("cid", cid);
  const resp = await fetch("/api/preview/plane.png?" + q);
  if (resp.status === 409) {
    const body = await resp.json().catch(() => ({}));
    if (body.superseded) return;
    // a request for the live camera that was already on its way when it was stopped (or ended): nothing to report here, the
    // live status line says why the camera is off
    if (q.get("src") === "live" && /not yours/.test(body.error || "")) return;
    const err = new Error(body.error || "the preview is not available now");
    err.blocked = !body.error || /camera is in use/.test(body.error);
    throw err;
  }
  if (!resp.ok) throw new Error(await errorText(resp));
  const bmp = await createImageBitmap(await resp.blob());
  if (q.get("src") !== src.kind) return;   // the source was changed while this was on its way: its image is not wanted now
  last = { lo: +resp.headers.get("X-Lo"), hi: +resp.headers.get("X-Hi") };
  cur = { bmp, r, ds, low, z: +q.get("z"), q, name: resp.headers.get("X-Source") || "preview",
          view: resp.headers.get("X-View") || "preview", frame: +resp.headers.get("X-Frame") || 0 };
  paint();
  note("");
}

// ---- the camera is in use (sampling is running): say so on the canvas, and carry on by itself when it stops ----------
let blockedTimer = null;

function showBlocked(msg) {
  const full = `${msg}. Stop sampling on the Config page; this page carries on by itself once the camera is free.`;
  note(full);
  cur = null;
  sizeCanvas();
  const s = dpr();
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, cv.width, cv.height);
  ctx.fillStyle = "#fff";
  ctx.font = `${17 * s}px system-ui`;
  ctx.textAlign = "center";
  const lines = [];
  let line = "";
  for (const w of full.split(" ")) {
    if (line && ctx.measureText(line + " " + w).width > cv.width * 0.8) { lines.push(line); line = w; } else line = line ? line + " " + w : w;
  }
  lines.push(line);
  lines.forEach((t, i) => ctx.fillText(t, cv.width / 2, cv.height / 2 + (i - (lines.length - 1) / 2) * 24 * s));
  if (!blockedTimer) blockedTimer = setInterval(checkUnblocked, 3000);
}

async function checkUnblocked() {
  try {
    const r = await fetch("/api/preview/info?cid=" + cid, { cache: "no-store" });
    const i = await r.json();
    if (i.busy) return;
    clearInterval(blockedTimer);
    blockedTimer = null;
    note("");
    schedule();
  } catch (e) { /* keep waiting */ }
}

function schedule() {
  wait(true);
  if (busy) { pending = true; return; }
  busy = true;
  render().catch((e) => { if (e.blocked) showBlocked(e.message); else note(e.message); }).finally(() => {
    busy = false;
    if (pending) { pending = false; schedule(); } else if (!draft) wait(false);
  });
}

// a change that is likely to keep going (slider, pan, zoom, frame): low resolution until it stops
function touch() {
  if (viewMode === "preview") {
    draft = true;
    wait(true);
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { draft = false; schedule(); }, SETTLE_MS);
  }
  schedule();
}

// ---- drawing ------------------------------------------------------------------------------------------------------
function sizeCanvas() {
  const w = Math.round(cv.clientWidth * dpr()), h = Math.round(w * H / W);
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
}
function blank() {   // nothing to show: the live camera is not running
  cur = null;
  showProbe();
  sizeCanvas();
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, cv.width, cv.height);
}

function niceLength(umPerPx, maxPx) {
  let best = 1;
  for (const l of [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]) if (l / umPerPx <= maxPx) best = l;
  return best;
}
const lengthText = (um) => (um >= 1000 ? `${um / 1000} mm` : `${um} µm`);

function text(t, x, y) { ctx.strokeText(t, x, y); ctx.fillText(t, x, y); }
function outlined(dark) {
  const s = dpr();
  ctx.fillStyle = dark ? "#000" : "#fff";
  ctx.strokeStyle = dark ? "#fff" : "#000";
  ctx.lineWidth = 3 * s;
  ctx.font = `${13 * s}px system-ui`;
}

function drawGrid(r, dark) {  // fixed to the window: the hologram moves beneath it
  const um = cfg.pixel_um * r.w / cv.width, spacing = niceLength(um, cv.width * 0.15), step = spacing / um, s = dpr();
  ctx.save();
  ctx.lineWidth = s;
  ctx.setLineDash([6 * s, 6 * s]);
  ctx.strokeStyle = dark ? "rgba(0,70,200,0.7)" : "rgba(255,210,0,0.75)";
  ctx.beginPath();
  for (let u = 0; u < cv.width; u += step) { ctx.moveTo(Math.round(u) + 0.5, 0); ctx.lineTo(Math.round(u) + 0.5, cv.height); }
  for (let v = 0; v < cv.height; v += step) { ctx.moveTo(0, Math.round(v) + 0.5); ctx.lineTo(cv.width, Math.round(v) + 0.5); }
  ctx.stroke();
  ctx.restore();
  return spacing;
}

// The raw view: the server marks saturated pixels (or blocks with one) 255, a value the camera never gives; they are drawn red here, and the
// grey levels of the rest are kept for the readout under the pointer. Returns the percentage of saturated pixels shown.
function markSaturated() {
  const img = ctx.getImageData(0, 0, cv.width, cv.height), d = img.data;
  const gray = new Uint8Array(cv.width * cv.height);
  let sat = 0;
  for (let i = 0, j = 0; i < d.length; i += 4, j++) {
    const v = d[i];
    gray[j] = v;
    if (v >= 250) { d[i + 1] = 0; d[i + 2] = 0; sat++; }
  }
  ctx.putImageData(img, 0, 0);
  cur.gray = gray;
  return 100 * sat / gray.length;
}

// the intensity under the pointer in the raw view (x, y in sensor pixels as seen from the camera end, and the camera's level 0 to 225)
let probePos = null;
function showProbe() {
  const el = $("probe");
  if (!probePos || !cur || cur.view !== "raw" || !cur.gray) { el.textContent = ""; return; }
  const cx = Math.floor(probePos.x * cv.width / cv.clientWidth), cy = Math.floor(probePos.y * cv.height / cv.clientHeight);
  if (cx < 0 || cy < 0 || cx >= cv.width || cy >= cv.height) { el.textContent = ""; return; }
  const v = cur.gray[cy * cv.width + cx], r = cur.r;
  const px = Math.floor(r.x + (cx + 0.5) * r.w / cv.width), py = Math.floor(r.y + (cy + 0.5) * r.h / cv.height);
  el.textContent = `x ${px}  y ${py}  level ${v >= 250 ? "saturated" : v}${cur.ds > 1 ? ` (mean of ${cur.ds} x ${cur.ds} pixels)` : ""}`;
}
cv.addEventListener("pointermove", (e) => {
  probePos = { x: e.offsetX, y: e.offsetY };
  showProbe();
  if (measuring && cur && meas.a && !meas.b && !pointers.size) { meas.hover = toSensor(e.offsetX, e.offsetY); requestMeasurePaint(); }   // the line follows the pointer until the second click
});
cv.addEventListener("pointerleave", () => { probePos = null; showProbe(); });

// ---- measure tool: two clicks give a line and its length. The points are kept in sensor pixels (the image's own pixel grid), so the line stays on the
// same features when the view is panned or zoomed, and is drawn in paint(), so a saved view carries it.
let measuring = false;
let meas = { a: null, b: null, hover: null };
const MEASURE_COLOUR = "#ff2bd6";        // magenta: distinct from the grey image and its white, black and saturated-red marks
const toSensor = (ox, oy) => {
  const r = cur.r;
  return { x: r.x + (ox * cv.width / cv.clientWidth) * r.w / cv.width, y: r.y + (oy * cv.height / cv.clientHeight) * r.h / cv.height };
};
const toCanvas = (p) => ({ x: (p.x - cur.r.x) * cv.width / cur.r.w, y: (p.y - cur.r.y) * cv.height / cur.r.h });
const measureUm = (a, b) => Math.hypot(b.x - a.x, b.y - a.y) * cfg.pixel_um;
function measureText(um) { return um >= 1000 ? `${(um / 1000).toFixed(3)} mm` : `${um.toFixed(um < 100 ? 1 : 0)} µm`; }
function drawMeasure() {
  const a = meas.a, b = meas.b || meas.hover;
  if (!measuring || !a) return;
  const s = dpr(), A = toCanvas(a);
  ctx.save();
  ctx.lineCap = "round";
  const mark = (P) => { ctx.beginPath(); ctx.arc(P.x, P.y, 4 * s, 0, 2 * Math.PI); ctx.stroke(); };
  const end = b ? toCanvas(b) : null;
  for (const pass of [0, 1]) {            // a dark outline first, then the colour, so the line shows on light and dark backgrounds alike
    ctx.strokeStyle = pass ? MEASURE_COLOUR : "#000";
    ctx.lineWidth = (pass ? 2 : 5) * s;
    if (end) { ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.lineTo(end.x, end.y); ctx.stroke(); }
    mark(A);
    if (end) mark(end);
  }
  if (end) {
    const um = measureUm(a, b), mx = (A.x + end.x) / 2, my = (A.y + end.y) / 2;
    let nx = -(end.y - A.y), ny = end.x - A.x;           // beside the line: the side that is higher on the screen
    const n = Math.hypot(nx, ny) || 1;
    nx /= n; ny /= n;
    if (ny > 0) { nx = -nx; ny = -ny; }
    ctx.font = `bold ${15 * s}px system-ui`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineWidth = 4 * s;
    ctx.strokeStyle = "#000";
    ctx.fillStyle = MEASURE_COLOUR;
    const tx = Math.max(40 * s, Math.min(cv.width - 40 * s, mx + nx * 22 * s)), ty = Math.max(12 * s, Math.min(cv.height - 12 * s, my + ny * 22 * s));
    ctx.strokeText(measureText(um), tx, ty);
    ctx.fillText(measureText(um), tx, ty);
  }
  ctx.restore();
}
let measurePaintQueued = false;
const requestMeasurePaint = () => {            // a mouse move can arrive faster than the image can be redrawn
  if (measurePaintQueued) return;
  measurePaintQueued = true;
  requestAnimationFrame(() => { measurePaintQueued = false; paint(); });
};
function setMeasuring(on) {
  measuring = on;
  meas = { a: null, b: null, hover: null };
  $("measure").classList.toggle("on", on);
  cv.classList.toggle("measuring", on);
  paint();
}
$("measure").onclick = () => setMeasuring(!measuring);
function measureClick(ox, oy) {                 // a click (not a drag) on the image while measuring
  if (!measuring || !cur) return;
  const p = toSensor(ox, oy);
  if (!meas.a || meas.b) meas = { a: p, b: null, hover: null };       // the first point, or a new line after a finished one
  else { meas.b = p; meas.hover = null; }
  paint();
}

function paint() {
  if (!cur) return;
  const s = dpr(), m = 14 * s, dark = $("inv").checked, r = cur.r;
  ctx.imageSmoothingEnabled = cur.ds > 1;
  ctx.drawImage(cur.bmp, 0, 0, cv.width, cv.height);
  const satPct = cur.view === "raw" ? markSaturated() : null;
  ctx.save();
  outlined(dark);
  const um = cfg.pixel_um * r.w / cv.width, bar = niceLength(um, cv.width * 0.25), px = bar / um;
  ctx.fillRect(m, cv.height - m - 5 * s, px, 5 * s);
  text(lengthText(bar), m, cv.height - m - 9 * s);
  if ($("grid").checked) { const sp = drawGrid(r, dark); outlined(dark); text("grid " + lengthText(sp), m, m + 10 * s); }
  ctx.textAlign = "right";
  const lines = [cur.name];
  if (cur.view === "preview") lines.push(`z ${cur.z.toFixed(2)} mm`, cur.low ? "low res" : "full res");
  else lines.push("raw image", `${satPct.toFixed(1)} % saturated`);
  if (cur.frame) lines.push(`frame ${cur.frame}`);
  lines.forEach((t, i) => text(t, cv.width - m, m + (10 + 18 * i) * s));
  ctx.restore();
  drawAutoRegion();
  drawMeasure();
  showProbe();
}

// the part of the live image that auto save watches (the central two thirds each way), drawn while it is armed
function drawAutoRegion() {
  const au = live.auto;
  if (!(src.kind === "live" && au && au.armed && au.region)) return;
  const [fx0, fy0, fx1, fy1] = au.region, s = dpr();
  const A = toCanvas({ x: fx0 * W, y: fy0 * H }), B = toCanvas({ x: fx1 * W, y: fy1 * H });
  ctx.save();
  for (const pass of [0, 1]) {             // a dark outline first, then the colour, so the box shows on light and dark backgrounds
    ctx.strokeStyle = pass ? "#00e5ff" : "#000";
    ctx.lineWidth = (pass ? 2 : 5) * s;
    ctx.setLineDash([10 * s, 6 * s]);
    ctx.strokeRect(A.x, A.y, B.x - A.x, B.y - A.y);
  }
  ctx.restore();
}

// ---- save: exactly the view on screen ------------------------------------------------------------------------
function saveName() {
  const c = cur.r, q = cur.q, u = cfg.pixel_um;
  const stem = cur.name.replace(/[^A-Za-z0-9._-]/g, "_");
  const display = [q.get("mode") === "static" ? "L" + (+q.get("hi")).toPrecision(2) : "A" + (+q.get("clip")).toFixed(1),
                   "g" + (+q.get("gamma")).toFixed(2), q.get("inv") === "1" ? "dark" : "light"];
  // raw: just the camera's pixels; preview: the display settings, depth and resolution too
  const code = cur.view === "raw" ? ["raw"] : (q.get("src") === "live" && live.background && live.background.state === "done" ? ["bg"] : []).concat(display);
  if ($("grid").checked) code.push("grid");
  const depth = cur.view === "preview" ? `_z${cur.z.toFixed(2)}mm` : "";
  return `preview_${stem}_x${Math.round((c.x + c.w / 2) * u)}um_y${Math.round((c.y + c.h / 2) * u)}um${depth}_` +
         `w${Math.round(c.w * u)}um_${cur.view === "preview" ? (cur.low ? "low" : "full") + "_" : ""}${code.join("_")}.png`;
}
$("savev").onclick = () => {
  if (!cur) return;
  const name = saveName();
  cv.toBlob((b) => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name; a.click(); });
};

// ---- controls ---------------------------------------------------------------------------------------------------------
function setOff(el, off) {
  el.classList.toggle("off", off);
  el.querySelectorAll("input,button,select").forEach((e) => { e.disabled = off; });
}
// which controls apply: raw shows the camera's pixels only; preview has everything
function updateControls() {
  const pre = viewMode === "preview", raw = viewMode === "raw";
  for (const [id, m] of [["vraw", "raw"], ["vpre", "preview"]]) $(id).classList.toggle("on", viewMode === m);
  $("capture").hidden = src.kind !== "capture";
  $("livebox").hidden = src.kind !== "live";
  $("bauto").classList.toggle("on", !locked);
  $("block").classList.toggle("on", locked);
  setOff($("zrow"), !pre);
  setOff($("gcontrast"), raw);
  setOff($("gclip"), raw || locked);   // clip belongs to auto contrast; gamma applies to both
  setOff($("ggamma"), raw);
  $("inv").disabled = raw;
  $("linv").classList.toggle("off", raw);
  $("dr").classList.toggle("off", !pre);
  $("dr").querySelectorAll("input,button").forEach((e) => { e.disabled = !pre; });
  const frames = src.kind === "run" && src.count > 1;   // the frame slider is for runs with more than one frame
  setOff($("framebox"), !frames);
  $("auxline").textContent = src.kind === "run" ? runAux[src.run] || "" : "";
  $("auxline").hidden = !$("auxline").textContent;
  if (src.kind === "run") {
    $("frame").max = Math.max(0, src.count - 1);
    $("frame").value = src.index;
    $("framev").textContent = `${src.index + 1} / ${src.count.toLocaleString()}`;
  } else {
    $("framev").textContent = src.kind === "live" ? "" : "1 / 1";
  }
}
const modeButtons = updateControls;
function setView(mode) {
  viewMode = mode;
  draft = false;
  updateControls();
  schedule();
}
$("vraw").onclick = () => setView("raw");
$("vpre").onclick = () => setView("preview");
$("bauto").onclick = () => { locked = false; modeButtons(); schedule(); };
$("block").onclick = () => {          // freeze the range of the image now showing (a second press while locked changes nothing: press auto first)
  if (locked || !cur) return;
  lim = { lo: last.lo, hi: last.hi };
  locked = true;
  modeButtons();
  schedule();
};
$("z").oninput = () => { setZ($("z").value); touch(); };
$("inv").onchange = schedule;
$("grid").onchange = paint;
$("clip").oninput = () => { $("clipv").textContent = (+$("clip").value).toFixed(1) + "%"; schedule(); };
$("gamma").oninput = () => { $("gamv").textContent = (+$("gamma").value).toFixed(2); schedule(); };

// reconstruction settings
for (const [key, id] of Object.entries(CFG_FIELDS)) {
  $(id).onchange = () => {
    const v = parseFloat($(id).value), [lo, hi] = CFG_LIMITS[key];
    cfg[key] = isNaN(v) ? cfg[key] : Math.min(hi, Math.max(lo, key === "zstep" ? Math.round(v * 100) / 100 : v));
    $(id).value = cfg[key];
    saveCfg();
    zrange();
    schedule();
  };
}
$("cfgreset").onclick = () => { loadCfgDefaults(); };
// the refractive index recorded with the image source (a run's frames, or the Config page's setting for the live camera) replaces the one in the
// reconstruction settings whenever the source is chosen, and with the defaults button; typing a value there overrides it until then
function sourceIndex() {
  if (src.kind === "run") return runN[src.run];
  if (src.kind === "live") return info && info.aux ? info.aux.refractive_index : null;
  return null;
}
function takeIndex() {
  const n = sourceIndex();
  if (typeof n === "number" && n >= 1 && n <= 2) { cfg.n = n; showCfg(); }
  else if (src.kind === "run") { cfg.n = info.defaults.n; showCfg(); }       // frames from before the index was recorded: the default, not the last run's
}
function loadCfgDefaults() {
  cfg = Object.assign({}, info.defaults);
  takeIndex();
  saveCfg();
  showCfg();
  zrange();
  schedule();
}

// the arrow buttons: one step per press, repeating while held (and always stopping when the finger or mouse is released
// anywhere, or the touch is cancelled)
function nudge(id, dir) {
  const el = $(id);
  if (el.disabled) return;
  const step = id === "z" ? cfg.zstep : +el.step || 1;
  const v = Math.min(+el.max, Math.max(+el.min, +el.value + dir * step));
  el.value = v.toFixed(Math.max((String(step).split(".")[1] || "").length, step >= 1 ? 0 : 2));
  el.dispatchEvent(new Event("input"));
}
const holds = new Set();
const releaseAll = () => { holds.forEach((f) => f()); holds.clear(); };
for (const ev of ["pointerup", "pointercancel", "touchend", "touchcancel", "contextmenu"]) document.addEventListener(ev, releaseAll, true);
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", releaseAll);
document.querySelectorAll(".nb").forEach((b) => {
  let delay = null, timer = null, n = 0;
  const stop = () => { clearTimeout(delay); clearInterval(timer); delay = timer = null; };
  const go = () => { if (b.disabled || ++n > 400) { stop(); return; } nudge(b.dataset.t, +b.dataset.d); };
  b.onpointerdown = (e) => {
    e.preventDefault();
    stop();
    n = 0;
    go();
    delay = setTimeout(() => { timer = setInterval(go, 110); }, 350);
    holds.add(stop);
  };
  b.oncontextmenu = (e) => e.preventDefault();
  for (const ev of ["pointerup", "pointerleave", "pointercancel", "lostpointercapture"]) b.addEventListener(ev, stop);
});

// zoom and pan: wheel, buttons, one-finger drag and two-finger pinch
function zoomAt(factor, mx, my) {
  const r = region(), fx = mx / cv.clientWidth, fy = my / cv.clientHeight;
  const px = view.x + fx * r.w, py = view.y + fy * r.h;
  view.zoom = Math.max(1, Math.min(32, view.zoom * factor));
  const n = region();
  view.x = px - fx * n.w;
  view.y = py - fy * n.h;
  touch();
}
function panBy(dx, dy) {
  const k = region().w / cv.clientWidth;
  view.x -= dx * k;
  view.y -= dy * k;
  touch();
}
cv.onwheel = (e) => { e.preventDefault(); zoomAt(e.deltaY < 0 ? 1.25 : 0.8, e.offsetX, e.offsetY); };
$("zin").onclick = () => zoomAt(1.5, cv.clientWidth / 2, cv.clientHeight / 2);
$("zout").onclick = () => zoomAt(1 / 1.5, cv.clientWidth / 2, cv.clientHeight / 2);
$("zfit").onclick = () => { view.zoom = 1; view.x = view.y = 0; touch(); };
const pointers = new Map();
let pinch = null;
const two = () => {
  const [a, b] = [...pointers.values()];
  return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2 };
};
let downAt = null;             // where a single pointer went down, to tell a click from a drag
cv.onpointerdown = (e) => {
  try { cv.setPointerCapture(e.pointerId); } catch (err) { /* not an active pointer */ }
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  pinch = pointers.size === 2 ? two() : null;
  downAt = pointers.size === 1 ? { x: e.clientX, y: e.clientY, moved: false } : null;
};
cv.onpointermove = (e) => {
  const p = pointers.get(e.pointerId);
  if (!p) return;
  const n = { x: e.clientX, y: e.clientY };
  if (pointers.size === 1) {
    if (downAt && Math.hypot(n.x - downAt.x, n.y - downAt.y) > 6) downAt.moved = true;
    pointers.set(e.pointerId, n);
    if (!measuring || (downAt && downAt.moved)) panBy(n.x - p.x, n.y - p.y);       // while measuring, only a drag pans; a click places a point
  } else if (pointers.size === 2 && pinch) {
    pointers.set(e.pointerId, n);
    const t = two(), rc = cv.getBoundingClientRect();
    zoomAt(t.d / pinch.d, pinch.mx - rc.left, pinch.my - rc.top);
    panBy(t.mx - pinch.mx, t.my - pinch.my);
    pinch = t;
  }
};
const lift = (e) => { pointers.delete(e.pointerId); pinch = null; };
cv.onpointerup = (e) => {
  const click = e.type === "pointerup" && downAt && !downAt.moved && pointers.size === 1 && pointers.has(e.pointerId);
  lift(e);
  if (click) measureClick(e.offsetX, e.offsetY);
  downAt = null;
};
cv.onpointercancel = lift;
window.addEventListener("resize", schedule);

// ---- the image source -------------------------------------------------------------------------------------------
async function capture() {
  const btn = $("capture");
  btn.disabled = true;
  note("Capturing… this takes a few seconds.");
  try {
    const r = await fetch("/api/capture", { method: "POST", headers: { "X-CANARY": "1" } });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `HTTP ${r.status}`);
    info.capture = body.meta;
    await loadRuns();
    note("");
    schedule();
  } catch (e) {
    note("Capture failed: " + e.message);
  } finally {
    btn.disabled = false;
  }
}
$("capture").onclick = capture;

$("frame").oninput = () => {
  src.index = +$("frame").value;
  updateControls();
  touch();
};
async function chooseSource() {
  const v = $("src").value;
  if (live.owner && v !== "live") {                       // leaving the live camera: let go of it first
    await liveCall("stop").catch(() => {});
    for (let i = 0; i < 40 && live.active; i++) { await new Promise((r) => setTimeout(r, 250)); await refreshLive(); }
  }
  if (v === "live") {
    src = { kind: "live" };
    if (!(live.owner && live.state === "running")) blank();   // no image from an earlier source or an earlier session
  } else if (v === "capture") {
    src = { kind: "capture" };
    if (!info.capture) blank();                            // nothing captured yet: no image from the earlier source stays on screen
  } else {
    const run = v.slice(4);
    const r = await fetch("/api/preview/frame?run=" + encodeURIComponent(run));
    if (!r.ok) { note(await errorText(r)); return; }
    src = { kind: "run", run, count: (await r.json()).count, index: 0 };
  }
  takeIndex();
  if (measuring) setMeasuring(true);      // a new source: the line goes, the tool stays on
  updateControls();
  setLive(live);
  schedule();
}
$("src").onchange = chooseSource;

// ---- the live camera ----------------------------------------------------------------------------------------------
async function liveCall(action, extra) {
  const r = await fetch("/api/preview/live/" + action, { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                                         body: JSON.stringify(Object.assign({ cid }, extra || {})) });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(body.error || `HTTP ${r.status}`); e.taken = !!body.taken; throw e; }
  if (body.live) setLive(body.live);
  return body;
}
// another connection has the camera: this one is returned to the status page, with the reason
function moveAway() {
  try { sessionStorage.setItem("canary.notice", "The live camera was started from another connection, so the preview is not available from here."); } catch (e) { /* no notice */ }
  location.replace("/");
}
function backgroundText(bg) {
  const s = bg.stats;
  if (bg.state === "recording") return `Recording: ${bg.frames} of ${bg.target} frames, one every ${bg.interval_s} s.`;
  if (!s) return "No background recorded.";
  const sign = (v) => (v >= 0 ? "+" : "") + v.toFixed(1);
  return `${s.frames} frames over ${s.duration_s} s: mean level ${s.mean_level.toFixed(1)} (1st to 99th percentile ${s.p1.toFixed(0)} to ${s.p99.toFixed(0)}), ` +
    `${s.saturated_pct.toFixed(1)} % saturated, ${s.dark_pct.toFixed(1)} % dark.\n` +
    `Noise per pixel ${s.sigma_median.toFixed(2)} grey levels (median), ${s.sigma_p95.toFixed(2)} (95th percentile); noise of the average ${s.sigma_mean.toFixed(2)}.\n` +
    `Brightness changed by ${sign(s.brightness_change)} grey levels (${sign(s.brightness_change_pct)} %) during the recording; ` +
    `the first and last frames differ by ${s.drift_rms.toFixed(2)} rms (noise alone: ${s.drift_expected.toFixed(2)}).\n` +
    s.verdict.map(([level, msg]) => (level === "ok" ? "\u2713 " : "\u26a0 ") + msg).join("\n");
}
function setLive(st) {
  const was = live;
  live = st;
  const bg = st.background || { state: "none", frames: 0, target: 10, interval_s: 2 };
  const on = st.owner && st.state === "running";
  $("livego").textContent = st.owner ? "Stop live camera" : "Start live camera";
  $("livestat").textContent = st.owner
    ? (st.state === "starting" ? "Starting the camera…"
       : st.state === "running" ? `Running: ${st.fps.toFixed(1)} frames/s, frame ${st.frame_id}${st.laser ? ", laser on" : ""}` : "Stopping…")
    : (st.ended || (st.error ? "Stopped: " + st.error : "The camera and the laser are off."));
  const recording = bg.state === "recording";
  $("bgcollect").disabled = !on || recording;
  $("bgcollect").textContent = recording ? `Recording ${bg.frames}/${bg.target}` : "Record";
  $("bgcollect").title = `Record a background: ${bg.target} frames, one every ${bg.interval_s} s (${Math.round((bg.target - 1) * bg.interval_s)} s), then recording stops and the statistics are shown. The camera should see the empty sample volume. Pressing it again records a new one.`;
  const rec = st.recording || { active: false };
  $("recgo").textContent = rec.active ? "Stop recording" : "Record images";
  $("recevery").disabled = !on || rec.active;
  recEveryShow();
  const done = st.recorded;
  const au = st.auto || { armed: false };
  $("autogo").disabled = !on;
  $("autogo").textContent = au.armed ? "Disarm auto save" : "Arm auto save";
  $("autoarea").disabled = !on || au.armed;
  $("autoframes").disabled = !on || au.armed;
  $("autostat").textContent = !au.armed ? "" : au.error ? `Armed; the last burst could not start: ${au.error}`
    : au.state === "burst" ? `Saving while it is in shot: ${rec.frames || 0} frames so far, at least ${au.frames} (${au.triggers} so far)`
    : au.state === "clearing" ? `Saved (${au.triggers} so far); waiting for the view to clear${au.last_run ? ", last run " + au.last_run : ""}`
    : `Watching: ${au.dark_pct} % dark now, saves at ${au.area_pct} % (${au.triggers} so far${au.last_run ? ", last run " + au.last_run : ""})`;
  const every = (k) => (k && k > 1 ? `, one frame in ${k} (${(5 / k).toPrecision(2)} Hz)` : "");
  $("recstat").textContent = rec.active ? `Recording to run ${rec.run}${every(rec.keep_every)}: ${rec.frames} frames, ${(rec.bytes / 1e6).toFixed(0)} MB, ${Math.round(rec.seconds)} s`
    : done ? `Recorded ${done.frames} frames in ${done.seconds} s (${done.ended}) to run ${done.run}${every(done.keep_every)}: see the Data page` : "";
  $("bgclear").disabled = !on || bg.state === "none";
  $("bgprog").value = bg.state === "done" ? 1 : bg.frames / bg.target;
  $("bgstat").style.whiteSpace = "pre-line";
  $("bgstat").textContent = backgroundText(bg);
  if (src.kind === "live" && !on && cur) blank();   // the camera has stopped: the last frame goes
  if (st.owner || src.kind !== "live") laserAsk(false);
  if (was.owner && !st.owner && st.ended) note(`The live camera ${st.ended}.`);
  updateControls();
  if (cur && !!(was.auto && was.auto.armed) !== !!(st.auto && st.auto.armed)) paint();   // the auto-save box appears and goes with it
}
async function refreshLive() {
  try {
    const st = await (await fetch("/api/preview/live/status?cid=" + cid, { cache: "no-store" })).json();
    setLive(st);
    if (st.active && !st.owner) moveAway();
  } catch (e) { /* the next poll */ }
}
async function pollLive() {
  await refreshLive();
  setTimeout(pollLive, live.state === "starting" || (live.recording && live.recording.active) || (live.auto && live.auto.armed) ? 1000 : 2500);
}
// Starting the live camera switches the laser on, so a dialog asks first: the laser is switched on only by its Confirm button
// (stopping needs none).
function laserAsk(show) {
  const d = $("laserdlg");
  if (show) {
    const l = live.laser_settings;
    $("laserdlg-set").textContent = l ? `Current ${l.duty_percent} %, pulse ${l.pulse_us} µs (set on the Config page).` : "";
  }
  if (show && !d.open) d.showModal();
  else if (!show && d.open) d.close();
}
$("livego").onclick = async () => {
  const btn = $("livego");
  if (!live.owner) {
    const l = live.laser_settings;
    if (l && l.duty_percent <= 0) { startLive(false); return; }       // the laser current is set to 0 (off): nothing to confirm
    laserAsk(true);
    return;
  }
  btn.disabled = true;
  try {
    await liveCall("stop");
    note("");
  } catch (e) {
    if (e.taken) moveAway(); else note(e.message);
  } finally {
    btn.disabled = false;
  }
};
$("lasercancel").onclick = () => laserAsk(false);
async function startLive(laser) {
  $("livego").disabled = true;
  try {
    note("Starting the camera… this takes a few seconds.");
    await liveCall("start", { laser });
  } catch (e) {
    if (e.taken) moveAway(); else note(e.message);
  } finally {
    $("livego").disabled = false;
  }
}
$("laserok").onclick = () => { laserAsk(false); return startLive(true); };
function recEvery() { const n = Math.round(parseFloat($("recevery").value)); return n >= 1 && n <= 1000 ? n : NaN; }
function recEveryShow() {
  const n = recEvery();
  const hz = 5 / n;
  $("recrate").textContent = isNaN(n) ? "N must be 1 to 1000" : `${n === 1 ? "st" : n === 2 ? "nd" : n === 3 ? "rd" : "th"} frame: ${hz >= 1 ? hz.toFixed(hz % 1 ? 1 : 0) : hz.toPrecision(2)} Hz`;
  const rec = live.recording && live.recording.active;
  $("recgo").disabled = !(live.owner && live.state === "running") || (!rec && isNaN(n));
}
$("recevery").addEventListener("input", recEveryShow);
$("autogo").onclick = () => liveCall("auto", live.auto && live.auto.armed ? { action: "stop" } : { action: "start", area_pct: parseFloat($("autoarea").value), frames: Math.round(parseFloat($("autoframes").value)) }).catch((e) => note(e.message));
$("recgo").onclick = () => liveCall("record", live.recording && live.recording.active ? { action: "stop" } : { action: "start", keep_every: recEvery() }).catch((e) => note(e.message));
$("bgcollect").onclick = () => liveCall("background", { action: "record" }).catch((e) => note(e.message));
$("bgclear").onclick = () => liveCall("background", { action: "clear" }).catch((e) => note(e.message));
// about two frames a second while the camera runs and this page is showing it
setInterval(() => { if (src.kind === "live" && live.owner && live.state === "running" && !busy && !document.hidden) schedule(); }, 500);
// closing the page or going to another one lets the camera go (an unreachable page is dropped by the server after 15 s)
window.addEventListener("pagehide", () => {
  if (live.owner) fetch("/api/preview/live/stop", { method: "POST", keepalive: true, headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                                    body: JSON.stringify({ cid }) });
});

async function loadRuns() {
  const sel = $("src");
  const keep = sel.value;
  sel.replaceChildren();
  const lv = document.createElement("option");
  lv.value = "live";
  lv.textContent = "Live camera (bench test)";
  sel.append(lv);
  try {
    const r = await fetch("/api/runs", { cache: "no-store" });
    if (r.ok) {
      for (const run of (await r.json()).runs) {
        if (!run.frames) continue;
        runAux[run.name] = auxText(run.aux);
        runN[run.name] = run.aux ? run.aux.refractive_index : null;
        const o = document.createElement("option");
        o.value = "run:" + run.name;
        o.textContent = `${run.name} (${run.frames.toLocaleString()} frames)`;
        sel.append(o);
      }
    }
  } catch (e) { /* the list is only a convenience */ }
  const options = [...sel.options].map((o) => o.value);
  sel.value = live.owner ? "live" : options.includes(keep) ? keep : (options.length < 2 ? "live" : options[1]);          // the first run if there is one, else the live camera
}

// ---- remembered open and closed sections --------------------------------------------------------------------------
for (const id of ["dd", "dr"]) {
  const d = $(id);
  try { if (localStorage.getItem("canary.preview." + id) === "1") d.open = true; } catch (e) { /* default */ }
  d.addEventListener("toggle", () => { try { localStorage.setItem("canary.preview." + id, d.open ? "1" : "0"); } catch (e) { /* not kept */ } });
}

async function init() {
  brand("preview");
  try {
    const r = await fetch("/api/preview/info?cid=" + cid, { cache: "no-store" });
    info = await r.json();
  } catch (e) {
    note("The instrument did not answer. Reload the page to try again.");
    return;
  }
  if (!info.available) {
    note(info.reason + ". The rest of the web interface is not affected.");
    for (const b of document.querySelectorAll("button,input,select")) b.disabled = true;
    return;
  }
  if (info.live && info.live.active && !info.live.owner) { moveAway(); return; }   // somebody else is running the camera
  if (info.live) live = info.live;
  W = info.frame.width;
  H = info.frame.height;
  loadCfg(info.defaults);
  showCfg();
  zrange();
  setZ((cfg.zmin + cfg.zmax) / 2);
  await loadRuns();
  modeButtons();
  ready = true;
  if (info.busy && !(info.live && info.live.owner)) showBlocked(`The preview is not available while the camera is in use by ${info.busy}`);
  await chooseSource();
  pollLive();
}
init();
