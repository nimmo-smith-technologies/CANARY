// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";

// The reconstruction preview page (issue #40): one hologram, one plane at a time, on request.
// One request is in flight at a time; the newest settings are sent when it comes back. While the view is
// moving the image is asked for at low resolution (the hologram binned 2 x 2 before processing) and the
// sharp image follows once it has been still for SETTLE_MS.

const $ = (id) => document.getElementById(id);
const cv = $("cv");
const ctx = cv.getContext("2d");
const SETTLE_MS = 150;
const CFG_KEY = "canary.preview.cfg";
const CFG_FIELDS = { pixel_um: "pix", wavelength_nm: "wl", n: "nidx", offset_mm: "offset", zmin: "zmin", zmax: "zmax", zstep: "zstep" };
const CFG_LIMITS = { pixel_um: [0.5, 50], wavelength_nm: [200, 1500], n: [1, 2], offset_mm: [0, 1000], zmin: [-1000, 2000],
                     zmax: [-1000, 2000], zstep: [0.1, 1000] };
const cid = Math.random().toString(36).slice(2, 10);  // the server drops a request once a newer one from this page has arrived

let info = null, W = 1280, H = 800, cfg = {};
let src = { kind: "capture" };  // or { kind: "run", run, count, index }
const view = { x: 0, y: 0, zoom: 1 };  // top-left of the visible region and the zoom, in full-size pixels
let cur = null;  // the image on screen: bitmap, region, depth, name and the request that made it
let last = { lo: 0, hi: 1 };  // the signal limits the server used for the last image
let locked = false, lim = null, resMode = "auto";
let draft = false, settleTimer = null, seq = 0, busy = false, pending = false, ready = false;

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
function limits() { return { lo: lim.lo, hi: lim.lo + (lim.hi - lim.lo) * Math.pow(2, +$("range").value) }; }

function params() {
  const r = region();
  let ds = Math.max(1, Math.floor(r.w / cv.width));
  const low = resMode === "low" || (resMode === "auto" && draft);
  if (low) ds = Math.max(2, ds * 2);
  const q = new URLSearchParams({
    src: src.kind, z: $("z").value, x: r.x, y: r.y, w: r.w - r.w % ds, h: r.h - r.h % ds, ds, proc: low ? 2 : 1,
    mode: locked && lim ? "static" : "auto", clip: $("clip").value, gamma: $("gamma").value, inv: $("inv").checked ? 1 : 0,
    pixel_um: cfg.pixel_um, wavelength_nm: cfg.wavelength_nm, n: cfg.n, offset_mm: cfg.offset_mm,
  });
  if (src.kind === "run") { q.set("run", src.run); q.set("index", src.index); }
  if (locked && lim) { const l = limits(); q.set("lo", l.lo); q.set("hi", l.hi); }
  return { q, r, ds, low };
}

async function errorText(resp) {
  try { return (await resp.json()).error || `HTTP ${resp.status}`; } catch (e) { return `HTTP ${resp.status}`; }
}

async function render() {
  if (!ready || !cv.clientWidth) return;
  sizeCanvas();
  const { q, r, ds, low } = params();
  q.set("seq", ++seq);
  q.set("cid", cid);
  const t0 = performance.now();
  const resp = await fetch("/api/preview/plane.png?" + q);
  if (resp.status === 409) {
    const body = await resp.json().catch(() => ({}));
    if (body.superseded) return;
    throw new Error(body.error || "the preview is not available now");
  }
  if (!resp.ok) throw new Error(await errorText(resp));
  const blob = await resp.blob(), t1 = performance.now();
  const bmp = await createImageBitmap(blob), t2 = performance.now();
  last = { lo: +resp.headers.get("X-Lo"), hi: +resp.headers.get("X-Hi") };
  cur = { bmp, r, ds, low, z: +q.get("z"), q, name: resp.headers.get("X-Source") || "preview" };
  paint();
  note("");
  const t3 = performance.now();
  $("hud").textContent = `${low ? "[low res] " : ""}${cur.name}  z ${(+$("z").value).toFixed(2)} mm  view ${r.w}x${r.h} px at (${r.x},${r.y})  ds ${ds}\n` +
    `contrast ${locked && lim ? "locked" : "auto"} ${last.lo.toPrecision(3)}..${last.hi.toPrecision(3)} (relative units)\n` +
    `total ${(t3 - t0).toFixed(0)} ms (request+server+transfer ${(t1 - t0).toFixed(0)}, decode ${(t2 - t1).toFixed(0)}, draw ${(t3 - t2).toFixed(0)})  ` +
    `${(blob.size / 1024).toFixed(0)} kB  cache ${resp.headers.get("X-Cache")}\n${resp.headers.get("Server-Timing") || ""}`;
}

function schedule() {
  wait(true);
  if (busy) { pending = true; return; }
  busy = true;
  render().catch((e) => note(e.message)).finally(() => {
    busy = false;
    if (pending) { pending = false; schedule(); } else if (!draft) wait(false);
  });
}

// a change that is likely to keep going (slider, pan, zoom, frame): low resolution until it stops
function touch() {
  if (resMode === "auto") {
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

function paint() {
  if (!cur) return;
  const s = dpr(), m = 14 * s, dark = $("inv").checked, r = cur.r;
  ctx.imageSmoothingEnabled = cur.ds > 1;
  ctx.drawImage(cur.bmp, 0, 0, cv.width, cv.height);
  ctx.save();
  outlined(dark);
  const um = cfg.pixel_um * r.w / cv.width, bar = niceLength(um, cv.width * 0.25), px = bar / um;
  ctx.fillRect(m, cv.height - m - 5 * s, px, 5 * s);
  text(lengthText(bar), m, cv.height - m - 9 * s);
  if ($("grid").checked) { const sp = drawGrid(r, dark); outlined(dark); text("grid " + lengthText(sp), m, m + 10 * s); }
  ctx.textAlign = "right";
  text(cur.name, cv.width - m, m + 10 * s);
  text(`z ${cur.z.toFixed(2)} mm`, cv.width - m, m + 28 * s);
  text(cur.low ? "low res" : "full res", cv.width - m, m + 46 * s);
  ctx.restore();
}

// ---- save: exactly the view on screen ------------------------------------------------------------------------
function saveName() {
  const c = cur.r, q = cur.q, u = cfg.pixel_um;
  const stem = cur.name.replace(/[^A-Za-z0-9._-]/g, "_");
  const code = [q.get("mode") === "static" ? "L" + (+q.get("hi")).toPrecision(2) : "A" + (+q.get("clip")).toFixed(1),
                "g" + (+q.get("gamma")).toFixed(2), q.get("inv") === "1" ? "dark" : "light"];
  if ($("grid").checked) code.push("grid");
  return `preview_${stem}_x${Math.round((c.x + c.w / 2) * u)}um_y${Math.round((c.y + c.h / 2) * u)}um_z${cur.z.toFixed(2)}mm_` +
         `w${Math.round(c.w * u)}um_${cur.low ? "low" : "full"}_${code.join("_")}.png`;
}
$("savev").onclick = () => {
  if (!cur) return;
  const name = saveName();
  cv.toBlob((b) => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name; a.click(); });
};

// ---- controls ---------------------------------------------------------------------------------------------------------
function modeButtons() {
  $("bauto").classList.toggle("on", !locked);
  $("block").classList.toggle("on", locked);
  for (const [group, off] of [["gclip", locked], ["grange", !locked]]) {  // clip is for auto, range for locked
    $(group).classList.toggle("off", off);
    $(group).querySelectorAll("input,button").forEach((e) => { e.disabled = off; });
  }
}
$("bauto").onclick = () => { locked = false; modeButtons(); schedule(); };
$("block").onclick = () => { if (!lim) lim = { lo: last.lo, hi: last.hi }; locked = true; modeButtons(); schedule(); };
$("lock").onclick = () => {
  lim = { lo: last.lo, hi: last.hi };
  $("range").value = 0;
  $("rngv").textContent = "×1.0";
  locked = true;
  modeButtons();
  schedule();
};
$("z").oninput = () => { setZ($("z").value); touch(); };
$("inv").onchange = schedule;
$("grid").onchange = paint;
$("clip").oninput = () => { $("clipv").textContent = (+$("clip").value).toFixed(1) + "%"; schedule(); };
$("gamma").oninput = () => { $("gamv").textContent = (+$("gamma").value).toFixed(2); schedule(); };
$("range").oninput = () => { $("rngv").textContent = "×" + Math.pow(2, +$("range").value).toFixed(2); schedule(); };
function setRes(mode) {
  resMode = mode;
  draft = false;
  for (const k of ["auto", "low", "full"]) $("r" + k).classList.toggle("on", k === mode);
  schedule();
}
$("rauto").onclick = () => setRes("auto");
$("rlow").onclick = () => setRes("low");
$("rfull").onclick = () => setRes("full");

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
function loadCfgDefaults() {
  cfg = Object.assign({}, info.defaults);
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
cv.onpointerdown = (e) => {
  try { cv.setPointerCapture(e.pointerId); } catch (err) { /* not an active pointer */ }
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  pinch = pointers.size === 2 ? two() : null;
};
cv.onpointermove = (e) => {
  const p = pointers.get(e.pointerId);
  if (!p) return;
  const n = { x: e.clientX, y: e.clientY };
  if (pointers.size === 1) {
    pointers.set(e.pointerId, n);
    panBy(n.x - p.x, n.y - p.y);
  } else if (pointers.size === 2 && pinch) {
    pointers.set(e.pointerId, n);
    const t = two(), rc = cv.getBoundingClientRect();
    zoomAt(t.d / pinch.d, pinch.mx - rc.left, pinch.my - rc.top);
    panBy(t.mx - pinch.mx, t.my - pinch.my);
    pinch = t;
  }
};
const lift = (e) => { pointers.delete(e.pointerId); pinch = null; };
cv.onpointerup = lift;
cv.onpointercancel = lift;
window.addEventListener("resize", schedule);

// ---- the image source -------------------------------------------------------------------------------------------
function showFrame() {
  $("framebox").hidden = src.kind !== "run";
  if (src.kind !== "run") return;
  const f = $("frame");
  f.max = Math.max(0, src.count - 1);
  f.value = src.index;
  $("framev").textContent = `${src.index + 1} / ${src.count.toLocaleString()}`;
}
$("frame").oninput = () => {
  src.index = +$("frame").value;
  showFrame();
  touch();
};
async function chooseSource() {
  const v = $("src").value;
  if (v === "capture") {
    src = { kind: "capture" };
  } else {
    const run = v.slice(4);
    const r = await fetch("/api/preview/frame?run=" + encodeURIComponent(run));
    if (!r.ok) { note(await errorText(r)); return; }
    src = { kind: "run", run, count: (await r.json()).count, index: 0 };
  }
  showFrame();
  schedule();
}
$("src").onchange = chooseSource;

async function loadRuns() {
  const sel = $("src");
  const keep = sel.value;
  sel.replaceChildren();
  const cap = document.createElement("option");
  cap.value = "capture";
  cap.textContent = info.capture ? `Latest captured image (${info.capture.captured_utc.replace("T", " ").replace("Z", " UTC")})`
                                 : "Latest captured image (none yet)";
  sel.append(cap);
  try {
    const r = await fetch("/api/runs", { cache: "no-store" });
    if (r.ok) {
      for (const run of (await r.json()).runs) {
        if (!run.frames) continue;
        const o = document.createElement("option");
        o.value = "run:" + run.name;
        o.textContent = `${run.name} (${run.frames.toLocaleString()} frames)`;
        sel.append(o);
      }
    }
  } catch (e) { /* the list is only a convenience */ }
  const options = [...sel.options].map((o) => o.value);
  sel.value = options.includes(keep) ? keep : (info.capture || options.length < 2 ? "capture" : options[1]);
}

// ---- remembered open and closed sections --------------------------------------------------------------------------
for (const id of ["dd", "dr", "dh"]) {
  const d = $(id);
  try { if (localStorage.getItem("canary.preview." + id) === "1") d.open = true; } catch (e) { /* default */ }
  d.addEventListener("toggle", () => { try { localStorage.setItem("canary.preview." + id, d.open ? "1" : "0"); } catch (e) { /* not kept */ } });
}

// ---- branding (as the status page) ------------------------------------------------------------------------------
async function brand() {
  try {
    const r = await fetch("/api/branding", { cache: "no-store" });
    if (!r.ok) return;
    const b = await r.json();
    document.title = b.title + " preview";
    const h = $("brand");
    if (b.logo) {
      const img = document.createElement("img");
      img.src = "/logo.svg";
      img.alt = b.title;
      if (b.logo === "default") {
        img.className = "logo";
        img.width = 480;
        img.height = 112;
        const wrap = document.createElement("span");
        wrap.className = "logo-wrap";
        wrap.append(img);
        h.replaceChildren(wrap);
      } else {
        img.className = "logo-custom";
        h.replaceChildren(img);
      }
      h.className = "has-logo";
    } else {
      h.textContent = b.title;
    }
    if (b.favicon) {
      const link = document.createElement("link");
      link.rel = "icon";
      link.type = "image/svg+xml";
      link.href = "/favicon.svg";
      document.head.append(link);
    }
    $("notice-text").textContent = b.notice || "";
  } catch (e) { /* the page works without branding */ }
}

async function init() {
  brand();
  try {
    const r = await fetch("/api/preview/info", { cache: "no-store" });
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
  W = info.frame.width;
  H = info.frame.height;
  loadCfg(info.defaults);
  showCfg();
  zrange();
  setZ((cfg.zmin + cfg.zmax) / 2);
  await loadRuns();
  modeButtons();
  ready = true;
  if (info.busy) note(`The preview is not available while the camera is in use by ${info.busy}.`);
  await chooseSource();
}
init();
