// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The collimation page (issue #5): sets up the flange trough, measures the two-slit target's pitch at two or more positions with the laser on, and reports how
// well the beam is collimated, how to turn the collimator's screws, and the plots behind it. The work is done on the instrument (web/collimate.py).

const API = "/api/collimate/";
let info = null, st = null, armed = false, busyAction = false, timer = null, chosenSpacing = null, viewing = null;

const fmt = (v, d) => (v == null || !isFinite(v) ? "–" : v.toFixed(d));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function call(method, path, body) {
  const opt = { method, cache: "no-store", headers: {} };
  if (method === "POST") { opt.headers["X-CANARY"] = "1"; opt.body = JSON.stringify(body || {}); }
  const r = await fetch(API + path, opt);
  let j = {};
  try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok || j.ok === false) throw new Error(j.error || `the instrument answered ${r.status}`);
  return j;
}

function say(text, bad) { const m = $("msg"); m.textContent = text || ""; m.className = bad ? "bad" : "muted"; }

// ---- the page's state --------------------------------------------------------------------------------------------------------------------
function layoutOf(spacing) { return info.spacings.find((s) => s.spacing === spacing); }
function currentSpacing() { return chosenSpacing != null ? chosenSpacing : st ? st.spacing : info.default_spacing; }
function measuredLabels() { return new Set((st ? st.measurements : []).map((m) => m.label)); }
function consts() { return (viewing && viewing.doc.constants) || info.constants; }
function active() { return st && st.job && ["starting", "capturing", "fitting"].includes(st.job.phase); }

function fillSpacings() {
  const sel = $("spacing");
  sel.replaceChildren(...info.spacings.map((s) => {
    const o = document.createElement("option");
    o.value = s.spacing;
    o.textContent = `${s.spacing}` + (s.spacing === info.default_spacing ? " (default)" : "") + (s.spacing === 3 ? " (the instrument's 50 mm)" : "");
    return o;
  }));
}

function fillPositions() {
  const lay = layoutOf(currentSpacing()), sel = $("pos"), keep = sel.value;
  const done = measuredLabels();
  sel.replaceChildren(...lay.positions.map((p) => {
    const o = document.createElement("option");
    o.value = p.label;
    const role = p.label === lay.near ? " – nearest the sensor" : p.label === lay.far ? " – furthest from the sensor" : "";
    o.textContent = `${p.label}: ${p.z_mm.toFixed(1)} mm from the sensor${role}` + (done.has(p.label) ? " ✓" : "");
    return o;
  }));
  if (keep && lay.positions.some((p) => p.label === keep)) sel.value = keep; else sel.value = nextLabel(lay);
}

// the next position to measure: the nearest, then the furthest, then whichever (the far one again when it was measured before the screws were turned)
function nextLabel(lay) {
  const done = measuredLabels();
  if (!done.has(lay.near)) return lay.near;
  if (!done.has(lay.far)) return lay.far;
  return lay.far;
}

// ---- the trough sketch --------------------------------------------------------------------------------------------------------------------
function drawJig() {
  const sp = currentSpacing(), lay = layoutOf(sp), sel = $("pos").value;
  const W = 700, H = 138, x0 = 40, x1 = W - 40, n = 8, step = (x1 - x0) / (n - 1);
  const gx = (k) => x0 + k * step;
  let s = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" class="jigsvg">`;
  s += `<rect x="${x0 - 26}" y="70" width="${x1 - x0 + 52}" height="24" rx="4" class="trough"/>`;
  for (let k = 0; k < n; k++) s += `<rect x="${gx(k) - 5}" y="70" width="10" height="24" class="groove"/><text x="${gx(k)}" y="110" class="gl">${k}</text>`;
  // the two flanges: the laser in groove 0 with its window towards the camera, the camera flange in groove `sp` with its window towards the laser
  s += `<rect x="${gx(0) - 5}" y="48" width="18" height="46" rx="3" class="fl laserfl"/><text x="${gx(0) + 4}" y="128" class="ft">laser flange</text>`;
  s += `<rect x="${gx(sp) - 13}" y="48" width="18" height="46" rx="3" class="fl camfl"/><text x="${gx(sp) - 4}" y="128" class="ft">camera flange</text>`;
  for (const p of lay.positions) {
    const k = parseInt(p.label, 10), side = p.label.slice(-1);
    const x = side === "A" ? gx(k) + 17 : gx(k + 1) - 17;
    const on = p.label === sel, done = measuredLabels().has(p.label);
    s += `<rect x="${x - 1.5}" y="${on ? 36 : 52}" width="3" height="${on ? 58 : 42}" class="tg${on ? " on" : ""}${done ? " done" : ""}"/>`;
    s += `<text x="${side === "A" ? x + 3 : x - 3}" y="${on ? 32 : 48}" text-anchor="${side === "A" ? "start" : "end"}" class="tl${on ? " on" : ""}">${p.label}</text>`;
  }
  s += `</svg>`;
  $("jig").innerHTML = s;
  $("gap").textContent = `windows would be ${lay.gap_mm.toFixed(1)} mm apart`;
  const p = lay.positions.find((q) => q.label === sel);
  $("jigtext").textContent = p ? `Groove ${p.label} puts the target ${p.z_mm.toFixed(1)} mm from the sensor.` : "";
  const k = parseInt(sel, 10), side = sel.slice(-1);
  $("instr").textContent = p
    ? `Place the target in groove ${sel} (between main grooves ${k} and ${k + 1}, the slot on the ${side === "A" ? "laser" : "camera"} side), standing upright with the slits vertical, then start the live preview, check that both slits lie on the lines, and press Measure.`
    : "";
}

// ---- measurements and the job --------------------------------------------------------------------------------------------------------
function renderMeasurements() {
  const list = $("mlist");
  list.replaceChildren();
  const ms = st.measurements;
  $("mcard").hidden = ms.length === 0;
  for (const m of ms) {
    const tr = document.createElement("tr");
    const flags = m.rejected ? `<span class="bad">left out</span>` : m.warnings.length ? `<span class="bad" title="${esc(m.warnings.join("; "))}">⚠ ${m.warnings.length}</span>` : `<span class="ok">good</span>`;
    tr.innerHTML = `<td><b>${esc(m.label)}</b>${m.carried ? ' <span class="muted small">(kept)</span>' : ""}</td><td>${fmt(m.z_mm, 1)} mm</td>` +
      `<td>${fmt(m.pitch_mm, 4)} ± ${fmt(m.pitch_err_mm, 4)} mm</td><td>${m.tilt_deg == null ? "–" : (m.tilt_deg >= 0 ? "+" : "−") + Math.abs(m.tilt_deg).toFixed(2) + "°"}</td><td>${flags}</td><td class="muted small">${esc(m.time || "")}${m.fit_s ? ` · fit ${m.fit_s} s` : ""}</td>`;
    list.append(tr);
    for (const w of m.warnings) {
      const wr = document.createElement("tr");
      wr.className = "warnrow";
      wr.innerHTML = `<td></td><td colspan="4" class="bad small">${esc(w)}</td>`;
      list.append(wr);
    }
  }
}

function renderJob() {
  const j = st.job, on = active();
  const pv = st.preview || {};
  $("go").disabled = on || busyAction || !info.available || !(pv.active && pv.state === "running" && pv.laser);
  $("pvstart").disabled = on || busyAction || !info.available;
  $("pvstop").disabled = on;
  $("stop").hidden = !on;
  $("pos").disabled = $("spacing").disabled = $("frames").disabled = on;
  const prog = $("prog");
  if (!j) { $("jobbox").hidden = true; return; }
  $("jobbox").hidden = false;
  if (j.phase === "starting") { prog.removeAttribute("value"); }
  else if (j.phase === "capturing") { prog.max = j.target_frames; prog.value = j.frames; }
  else if (j.phase === "fitting") { prog.removeAttribute("value"); }
  else { prog.max = 1; prog.value = j.phase === "done" ? 1 : 0; }
  const label = j.label ? `${j.label}: ` : "";
  $("jobmsg").textContent = label + (j.phase === "capturing" ? `${j.message} (${j.frames} of ${j.target_frames})` : j.message || "");
  $("jobmsg").className = j.phase === "error" ? "bad" : "muted";
}

// ---- the result -----------------------------------------------------------------------------------------------------------------------
function renderResult() {
  const r = st.report, card = $("resultcard");
  card.hidden = !(r && !r.error);
  $("savecard").hidden = card.hidden || !!viewing;
  if (card.hidden) return;
  const v = $("verdict");
  v.textContent = r.summary;
  v.className = "verdict " + r.verdict;
  $("advice").textContent = r.advice;
  $("turned").hidden = r.verdict === "collimated" || !!viewing;
  const rows = [
    ["Pair of positions", `${r.near} and ${r.far}` + (r.points > 2 ? ` (${r.points} positions in the line)` : "") + `, ${fmt(r.baseline_mm, 1)} mm apart`],
    ["Far / near pitch", `${fmt(r.ratio, 4)} ± ${fmt(r.ratio_err, 4)}`],
    ["The beam", r.spreading == null ? "parallel" : `${r.spreading ? "spreading" : "converging"}: the pitch changes ${fmt(Math.abs(r.change_pct_per_100mm), 3)} % in 100 mm`],
    ["Apparent source", r.source_mm == null ? "at infinity" : `${fmt(Math.abs(r.source_mm) / 1000, 2)} m ${r.source_mm > 0 ? "in front of" : "beyond"} the lens`],
    ["Fibre error", r.move_mm == null ? "–" : `${fmt(Math.abs(r.move_mm), 3)} ± ${fmt(r.move_err_mm, 3)} mm ${r.move_mm > 0 ? "too close to the lens" : "too far from the lens"}`],
    ["Screw turns", r.turns == null ? "–" : `${fmt(r.turns, 3)} ± ${fmt(r.turns_err, 3)} ${r.direction}, all three screws`],
    ["Limits", `collimated within ${consts().good_mm.toFixed(2)} mm, close within ${consts().fair_mm.toFixed(2)} mm of the fibre's right place`],
  ];
  $("nums").innerHTML = rows.map(([k, d]) => `<dt>${esc(k)}</dt><dd>${esc(d)}</dd>`).join("");
  plotPitch(r);
  plotProfiles();
  renderHistory(r);
}

function renderHistory(r) {
  const rounds = st.history.slice();
  rounds.push({ round: st.round, near: r.near, far: r.far, ratio: r.ratio, ratio_err: r.ratio_err, move_mm: r.move_mm, move_err_mm: r.move_err_mm, verdict: r.verdict, current: true });
  $("histbox").hidden = rounds.length < 2;
  if (rounds.length < 2) return;
  $("hlist").innerHTML = rounds.map((h) => `<tr><td>${h.round + 1}${h.current ? " (now)" : ""}</td><td>${esc(h.near)} / ${esc(h.far)}</td><td>${fmt(h.ratio, 4)}</td>` +
    `<td>${h.move_mm == null ? "–" : (h.move_mm > 0 ? "+" : "−") + fmt(Math.abs(h.move_mm), 2) + " mm"}</td><td class="${h.verdict}">${esc(h.verdict)}</td></tr>`).join("");
  plotHistory(rounds);
}

// ---- plots (SVG drawn here: no libraries) ------------------------------------------------------------------------------------------------
function ticks(lo, hi, count) {
  const span = hi - lo || 1, raw = span / count, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
  const out = [];
  for (let t = Math.ceil(lo / step - 1e-9) * step; t <= hi + 1e-9; t += step) out.push(+t.toFixed(10));
  return out;
}

function frame(W, H, m, xr, yr, xlabel, ylabel, xt, yt) {
  const px = (x) => m.l + (x - xr[0]) / (xr[1] - xr[0]) * (W - m.l - m.r);
  const py = (y) => H - m.b - (y - yr[0]) / (yr[1] - yr[0]) * (H - m.t - m.b);
  let s = `<rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" class="pf"/>`;
  for (const t of ticks(xr[0], xr[1], xt || 6)) s += `<line x1="${px(t)}" x2="${px(t)}" y1="${m.t}" y2="${H - m.b}" class="grid"/><text x="${px(t)}" y="${H - m.b + 14}" class="tick" text-anchor="middle">${+t.toPrecision(6)}</text>`;
  for (const t of ticks(yr[0], yr[1], yt || 4)) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${py(t)}" y2="${py(t)}" class="grid"/><text x="${m.l - 6}" y="${py(t) + 4}" class="tick" text-anchor="end">${+t.toPrecision(6)}</text>`;
  s += `<text x="${(m.l + W - m.r) / 2}" y="${H - 4}" class="axl" text-anchor="middle">${esc(xlabel)}</text>`;
  s += `<text x="12" y="${(m.t + H - m.b) / 2}" class="axl" text-anchor="middle" transform="rotate(-90 12 ${(m.t + H - m.b) / 2})">${esc(ylabel)}</text>`;
  return { s, px, py };
}

const svg = (W, H, body) => `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" class="plotsvg">${body}</svg>`;

function plotPitch(r) {
  const ms = st.measurements.filter((m) => m.pitch_mm), W = 700, H = 300, m = { l: 66, r: 16, t: 14, b: 44 };
  const near = ms[0], zmax = Math.max(...ms.map((q) => q.z_mm)) * 1.06, xr = [0, zmax];
  const line = (z) => 1 / (r.line.a - r.line.b * z);
  const ys = ms.flatMap((q) => [q.pitch_mm - 2 * (q.pitch_err_mm || 0), q.pitch_mm + 2 * (q.pitch_err_mm || 0)]).concat([line(0), line(zmax)]);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = Math.max((hi - lo) * 0.25, near.pitch_mm * 0.002);
  lo -= pad; hi += pad;
  const f = frame(W, H, m, xr, [lo, hi], "distance of the target from the sensor (mm)", "slit pitch on the sensor (mm)", 7, 5);
  let s = f.s;
  s += `<line x1="${f.px(0)}" x2="${f.px(zmax)}" y1="${f.py(near.pitch_mm)}" y2="${f.py(near.pitch_mm)}" class="ideal"/>`;
  s += `<line x1="${m.l + 10}" x2="${m.l + 34}" y1="${m.t + 13}" y2="${m.t + 13}" class="ideal"/><text x="${m.l + 40}" y="${m.t + 17}" class="note">collimated: the same pitch everywhere</text>`;
  let d = "";
  for (let i = 0; i <= 40; i++) { const z = zmax * i / 40; d += `${i ? "L" : "M"}${f.px(z).toFixed(1)},${f.py(line(z)).toFixed(1)}`; }
  s += `<path d="${d}" class="fitline"/>`;
  for (const q of ms) {
    const e = 2 * (q.pitch_err_mm || 0);
    s += `<line x1="${f.px(q.z_mm)}" x2="${f.px(q.z_mm)}" y1="${f.py(q.pitch_mm - e)}" y2="${f.py(q.pitch_mm + e)}" class="err"/>`;
    s += `<circle cx="${f.px(q.z_mm)}" cy="${f.py(q.pitch_mm)}" r="5" class="pt"/><text x="${f.px(q.z_mm)}" y="${f.py(q.pitch_mm) - 10}" class="ptl" text-anchor="middle">${esc(q.label)}</text>`;
  }
  $("plotpitch").innerHTML = svg(W, H, s) + `<p class="cap">Figure 1. Slit pitch against the target's distance from the sensor (error bars are twice the fit's error). The line is the beam's own change of pitch; the dashed line is what a parallel beam gives.</p>`;
}

function plotProfiles() {
  const ms = st.measurements.filter((m) => m.profile), parts = [];
  ms.forEach((q, i) => {
    const W = 700, H = 184, m = { l: 66, r: 16, t: 26, b: 36 }, n = q.profile.length, xr = [0, (n - 1) * q.step_mm];
    const all = q.profile.concat(q.curve), lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * 0.08 || 1;
    const f = frame(W, H, m, xr, [lo - pad, hi + pad], "position across the sensor (mm)", "grey level", 8, 3);
    let s = f.s, dots = "", fit = "";
    q.profile.forEach((v, k) => { dots += `${k ? "L" : "M"}${f.px(k * q.step_mm).toFixed(1)},${f.py(v).toFixed(1)}`; });
    q.curve.forEach((v, k) => { fit += `${k ? "L" : "M"}${f.px(k * q.step_mm).toFixed(1)},${f.py(v).toFixed(1)}`; });
    s += `<path d="${dots}" class="data"/><path d="${fit}" class="fitc"/>`;
    for (const c of q.centres_mm) s += `<line x1="${f.px(c)}" x2="${f.px(c)}" y1="${H - m.b}" y2="${H - m.b - 8}" class="ctick"/>`;
    s += `<text x="${m.l}" y="16" class="ptl">${esc(q.label)}</text><text x="${m.l + 28}" y="16" class="note">${q.z_mm.toFixed(1)} mm from the sensor, pitch ${q.pitch_mm.toFixed(4)} ± ${fmt(q.pitch_err_mm, 4)} mm</text>`;
    parts.push(svg(W, H, s));
  });
  $("plotprof").innerHTML = parts.join("") + `<p class="cap">Figure 2. The row-averaged slit pattern at each position (grey) and the fitted diffraction pattern (line); the ticks mark the fitted slit centres.</p>`;
}

function plotHistory(rounds) {
  const W = 700, H = 220, m = { l: 66, r: 16, t: 14, b: 44 }, vals = rounds.map((h) => h.move_mm == null ? 0 : h.move_mm), g = consts().good_mm;
  const lim = Math.max(...vals.map(Math.abs), g * 2) * 1.2, xr = [0.5, rounds.length + 0.5];
  const f = frame(W, H, m, xr, [-lim, lim], "round", "fibre error (mm)", rounds.length + 1, 4);
  let s = f.s;
  s += `<rect x="${f.px(xr[0])}" y="${f.py(g)}" width="${f.px(xr[1]) - f.px(xr[0])}" height="${f.py(-g) - f.py(g)}" class="band"/>`;
  let d = "";
  rounds.forEach((h, i) => {
    const y = h.move_mm == null ? 0 : h.move_mm, e = h.move_err_mm || 0;
    d += `${i ? "L" : "M"}${f.px(i + 1).toFixed(1)},${f.py(y).toFixed(1)}`;
    s += `<line x1="${f.px(i + 1)}" x2="${f.px(i + 1)}" y1="${f.py(y - e)}" y2="${f.py(y + e)}" class="err"/>`;
  });
  s += `<path d="${d}" class="fitline"/>`;
  rounds.forEach((h, i) => { s += `<circle cx="${f.px(i + 1)}" cy="${f.py(h.move_mm || 0)}" r="5" class="pt"/>`; });
  $("plothist").innerHTML = svg(W, H, s) + `<p class="cap">Figure 3. The fibre's error after each round of adjustment; positive: the fibre is too close to the lens. The band is the range counted as collimated.</p>`;
}

// ---- saved reports -----------------------------------------------------------------------------------------------------------------------
function renderReports(list) {
  renderOpenList(list);
  const box = $("reports");
  if (!list || !list.length) { box.textContent = ""; return; }
  box.innerHTML = `<p class="small muted">Saved reports:</p>` + list.map((n) => `<a href="${API}reports/${encodeURIComponent(n)}" download>${esc(n)}</a>`).join(" · ");
}

// ---- actions ---------------------------------------------------------------------------------------------------------------------------------
async function refresh() {
  try {
    st = await call("GET", "status");
    render();
  } catch (e) { say(e.message, true); }
  schedule();
}

function schedule() {
  clearTimeout(timer);
  if (viewing) return;
  timer = setTimeout(refresh, st && st.preview && st.preview.active ? 400 : active() ? 700 : 4000);
}

function render() {
  if (viewing) return;
  const sp = $("spacing");
  if (!active() && chosenSpacing == null) sp.value = st.spacing;
  if (chosenSpacing != null && st.measurements.length === 0) chosenSpacing = null;
  fillPositions();
  drawJig();
  renderMeasurements();
  renderJob();
  renderResult();
  const j = st.job;
  if (j && j.phase === "error") say(j.error, true);
  else if (j && j.phase === "done" && !busyAction) say(`Measured ${j.label}.`);
  renderPreview();
}

function renderPreview() {
  const p = st.preview || {}, f = p.frame, wrap = $("pvwrap");
  $("pvstart").hidden = !!p.active;
  $("pvstop").hidden = !p.active;
  $("pvmsg").textContent = p.active ? (p.state === "running" ? `Live: ${fmt(p.fps, 1)} frames per second` : "Starting the camera and the laser") : (p.message || "Not running: the measurement needs it");
  wrap.hidden = !f;
  if (!f) { $("pvtext").textContent = ""; return; }
  const src = `${API}preview.png?id=${f.id}`;
  if ($("pvimg").getAttribute("src") !== src) $("pvimg").src = src;
  $("sl1").style.left = `${f.lines[0] * 100}%`;
  $("sl2").style.left = `${f.lines[1] * 100}%`;
  wrap.style.opacity = p.active ? "1" : "0.55";
  const t = f.tilt_deg == null ? "rotation not measurable" : `pattern rotated ${f.tilt_deg >= 0 ? "+" : "−"}${Math.abs(f.tilt_deg).toFixed(2)}°`;
  $("pvtext").textContent = (p.active ? "" : `Preview stopped (last frame ${f.time}). `) + `Grey levels ${fmt(f.lo, 0)} to ${fmt(f.hi, 0)} of 255 as recorded (not stretched); ${t}. ` +
    "Both slits should lie on the lines (pink: left slit, blue: right slit) with their edges parallel to them: if not, turn the camera or slide the target and watch the preview, then press Measure.";
}

async function armLaser() {
  const l = st && st.laser ? st.laser : info.laser;
  if (l && l.duty_percent <= 0) { say("The laser current is set to 0: set it on the Config page first.", true); return false; }
  if (!armed) {
    const ok = await askConfirm("Laser active", ["The laser pulses with the camera while the live preview runs, until the preview is stopped, a measurement has taken its frames, or the preview has gone unwatched for 15 seconds (at most 15 minutes).",
      l ? `Current ${l.duty_percent} %, pulse ${l.pulse_us} µs (set on the Config page).` : ""].filter(Boolean), "Confirm");
    if (!ok) return false;
    armed = true;
  }
  return true;
}

async function previewStart() {
  if (!await armLaser()) return;
  busyAction = true;
  say("");
  try {
    const r = await call("POST", "preview-start", {});
    st = r.status;
    render();
  } catch (e) { say(e.message, true); }
  busyAction = false;
  refresh();
}

async function measure() {
  const lay = layoutOf(currentSpacing());
  if (!await armLaser()) return;
  busyAction = true;
  say("");
  try {
    const r = await call("POST", "measure", { spacing: lay.spacing, label: $("pos").value, frames: parseInt($("frames").value, 10) });
    st = r.status;
    render();
  } catch (e) { say(e.message, true); }
  busyAction = false;
  refresh();
}

async function simple(action, body, after) {
  try { const r = await call("POST", action, body); if (r.status) st = r.status; if (after) after(r); render(); } catch (e) { say(e.message, true); }
}

$("spacing").onchange = async () => {
  const v = parseInt($("spacing").value, 10);
  if (st && st.measurements.length && v !== st.spacing) {
    const ok = await askConfirm("Change the spacing", ["The measurements made at the other spacing are discarded."], "Discard and change");
    if (!ok) { $("spacing").value = st.spacing; return; }
    await simple("reset", {});
  }
  chosenSpacing = v;
  $("pos").value = "";
  fillPositions();
  drawJig();
};
$("pos").onchange = drawJig;
$("go").onclick = measure;
$("pvstart").onclick = previewStart;
$("pvstop").onclick = () => simple("preview-stop", {});
$("stop").onclick = () => simple("cancel", {});
$("turned").onclick = () => simple("new-round", {}, () => {
  $("turnedmsg").textContent = `Measure ${layoutOf(st.spacing).far} again (the nearest position's measurement is kept).`;
  $("pos").value = layoutOf(st.spacing).far;
  drawJig();
});
$("reset").onclick = async () => {
  if (!await askConfirm("Start again", ["All measurements and rounds are discarded."], "Discard")) return;
  chosenSpacing = null;
  await simple("reset", {});
};
$("print").onclick = () => window.print();
$("save").onclick = async () => {
  try {
    const r = await call("POST", "save", { note: $("savenote").value });
    $("savemsg").textContent = `Saved as ${r.name} on the instrument.`;
    renderReports(r.reports);
  } catch (e) { $("savemsg").textContent = e.message; $("savemsg").className = "bad"; }
};

// ---- viewing a saved report (no camera, no laser: the page draws the file's own data) ------------------------------------------------------
function openReport(doc, name) {
  if (!doc || typeof doc !== "object" || !doc.report || doc.report.error || !Array.isArray(doc.measurements)) throw new Error("this file is not a collimation report");
  clearTimeout(timer);
  viewing = { doc, name };
  st = { job: null, spacing: doc.spacing, round: doc.round || 0, measurements: doc.measurements, report: doc.report, history: doc.history || [], layout: doc.layout, laser: doc.laser, preview: { active: false } };
  for (const id of ["setup", "measure"]) $(id).hidden = true;
  $("viewbanner").hidden = false;
  const l = doc.laser;
  $("viewinfo").textContent = `${name ? name + ": " : ""}saved ${doc.saved || "(time unknown)"}` + (doc.instrument ? ` on ${doc.instrument}` : "") +
    `; camera flange in groove ${doc.spacing}, round ${(doc.round || 0) + 1}` + (l ? `; laser ${l.duty_percent} %, pulse ${l.pulse_us} µs` : "") + (doc.note ? `. Note: ${doc.note}` : ".");
  say("");
  renderMeasurements();
  renderResult();
  $("viewbanner").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeReport() {
  viewing = null;
  for (const id of ["setup", "measure"]) $(id).hidden = false;
  $("viewbanner").hidden = true;
  $("resultcard").hidden = $("savecard").hidden = $("mcard").hidden = true;
  refresh();
}

function renderOpenList(list) {
  const box = $("openlist");
  if (!list || !list.length) { box.textContent = ""; return; }
  box.innerHTML = `<p class="small muted">Stored on the instrument:</p>` + list.map((n) => `<div class="row"><span>${esc(n)}</span><button type="button" class="linkbtn" data-name="${esc(n)}">View</button></div>`).join("");
  for (const b of box.querySelectorAll("button[data-name]")) {
    b.onclick = async () => {
      $("openmsg").textContent = "";
      try { openReport(await call("GET", "reports/" + encodeURIComponent(b.dataset.name)), b.dataset.name); } catch (e) { $("openmsg").textContent = e.message; $("openmsg").className = "bad"; }
    };
  }
}

$("openfile").onchange = async () => {
  const f = $("openfile").files[0];
  $("openmsg").className = "muted";
  $("openmsg").textContent = "";
  if (!f) return;
  try {
    if (f.size > 20e6) throw new Error("this file is too large to be a collimation report");
    openReport(JSON.parse(await f.text()), f.name);
  } catch (e) { $("openmsg").textContent = e instanceof SyntaxError ? "this file is not valid JSON" : e.message; $("openmsg").className = "bad"; }
  $("openfile").value = "";
};
$("viewclose").onclick = closeReport;
$("viewprint").onclick = () => window.print();

(async function init() {
  brand("collimation");
  try {
    info = await call("GET", "info");
    fillSpacings();
    $("frames").value = info.frames;
    $("frames").min = info.frames_limits[0];
    $("frames").max = info.frames_limits[1];
    if (!info.available) { const n = $("note"); n.hidden = false; n.textContent = info.reason || "The collimation page needs numpy and scipy on the instrument."; }
    renderReports(info.reports);
    $("spacing").value = info.default_spacing;
    await refresh();
  } catch (e) { say(e.message, true); }
})();
