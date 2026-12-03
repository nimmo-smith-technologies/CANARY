// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The offset page: measures the two-slit offset target held on the camera window and on the laser window with the laser on, and shows the offset fitted from the two
// patterns (web/offset.py). The page's plots and live preview follow the collimation page's (collimate.js).

const API = "/api/offset/";
let info = null, st = null, armed = false, busyAction = false, timer = null, viewing = null;

const fmt = (v, d) => (v == null || !isFinite(v) ? "–" : v.toFixed(d));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const NAMES = { camera: "camera window", laser: "laser window" };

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
function active() { return st && st.job && ["starting", "capturing", "fitting"].includes(st.job.phase); }

// ---- plots (as on the collimation page) ----------------------------------------------------------------------------------------------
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

function plotChi(r) {
  const W = 700, H = 280, m = { l: 74, r: 16, t: 14, b: 44 }, xs = r.trials.map((t) => t[0]), ys = r.trials.map((t) => t[1]);
  const xr = [Math.min(...xs), Math.max(...xs)], lo = Math.min(...ys), hi = Math.max(...ys), pad = (hi - lo) * 0.06 || 1;
  const f = frame(W, H, m, xr, [lo - pad, hi + pad], "offset tried (mm)", "residual of both fits (noise units squared)", 8, 5);
  let s = f.s;
  if (r.err_mm) s += `<rect x="${f.px(r.offset_mm - r.err_mm)}" y="${m.t}" width="${f.px(r.offset_mm + r.err_mm) - f.px(r.offset_mm - r.err_mm)}" height="${H - m.t - m.b}" class="band"/>`;
  let d = "";
  r.trials.forEach((t, i) => { d += `${i ? "L" : "M"}${f.px(t[0]).toFixed(1)},${f.py(t[1]).toFixed(1)}`; });
  s += `<path d="${d}" class="fitline"/>`;
  for (const t of r.trials) s += `<circle cx="${f.px(t[0])}" cy="${f.py(t[1])}" r="3.5" class="pt"/>`;
  s += `<line x1="${f.px(r.offset_mm)}" x2="${f.px(r.offset_mm)}" y1="${m.t}" y2="${H - m.b}" class="ideal"/>`;
  $("plotchi").innerHTML = svg(W, H, s) + `<p class="cap">Figure 1. How well the two slit patterns are fitted for each offset tried (lower is better). The line marks the best offset; the band is its error, which includes an allowance for the pixel size and the laser's wavelength.</p>`;
}

function plotProfiles(r, positions) {
  const parts = [];
  ["camera", "laser"].forEach((k, i) => {
    const q = positions[k];
    if (!q) return;
    const W = 700, H = 184, m = { l: 66, r: 16, t: 26, b: 36 }, n = q.profile.length, xr = [0, (n - 1) * q.step_mm];
    const all = q.profile.concat(r.curves[i]), lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * 0.08 || 1;
    const f = frame(W, H, m, xr, [lo - pad, hi + pad], "position across the sensor (mm)", "grey level", 8, 3);
    let s = f.s, dots = "", fit = "";
    q.profile.forEach((v, j) => { dots += `${j ? "L" : "M"}${f.px(j * q.step_mm).toFixed(1)},${f.py(v).toFixed(1)}`; });
    r.curves[i].forEach((v, j) => { fit += `${j ? "L" : "M"}${f.px(j * q.step_mm).toFixed(1)},${f.py(v).toFixed(1)}`; });
    s += `<path d="${dots}" class="data"/><path d="${fit}" class="fitc"/>`;
    for (const c of r.centres_mm[i]) s += `<line x1="${f.px(c)}" x2="${f.px(c)}" y1="${H - m.b}" y2="${H - m.b - 8}" class="ctick"/>`;
    const z = r.trial_best + (i ? r.gap_mm : 0);
    s += `<text x="${m.l}" y="16" class="ptl">${esc(NAMES[k])}</text><text x="${m.l + 100}" y="16" class="note">fitted at ${z.toFixed(1)} mm from the sensor, pitch ${r.pitches_mm[i].toFixed(4)} mm</text>`;
    parts.push(svg(W, H, s));
  });
  $("plotprof").innerHTML = parts.join("") + `<p class="cap">Figure 2. The row-averaged slit pattern with the target on each window (grey) and the fitted diffraction pattern (line), shown at the best of the trial offsets; the ticks mark the fitted slit centres.</p>`;
}

// ---- rendering ----------------------------------------------------------------------------------------------------------------------------
function renderFacts() {
  const cur = st.current;
  $("facts").replaceChildren(...[
    ["Path length", `${fmt(st.gap_mm, 1)} mm` + (info.gap_ok ? "" : ` (the offset needs the 50 mm spine: set the path length on the Config page)`), !info.gap_ok],
    ["Saved offset", cur ? `${cur.offset_mm} mm` + (cur.err_mm != null ? ` ± ${cur.err_mm} mm` : "") + (cur.time ? `, measured ${cur.time}` : "") : "none: images carry no offset", false],
    ["Laser", st.laser ? `current ${st.laser.duty_percent} %, pulse ${st.laser.pulse_us} µs (set on the Config page)` : "unknown", false],
  ].flatMap(([a, b, bad]) => {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = a; dd.textContent = b; if (bad) dd.className = "bad";
    return [dt, dd];
  }));
  $("saved").textContent = cur ? `Offset ${cur.offset_mm} mm${cur.err_mm != null ? ` ± ${cur.err_mm} mm` : ""}, ${cur.method || "measured"}, ${cur.time || ""}. It is written into every image from the next start of sampling.` : "No offset is saved.";
  $("clear").disabled = !cur;
  const list = info.reports || [];
  const box = $("openlist");
  box.innerHTML = list.length ? `<p class="small muted">Stored on the instrument:</p>` + list.slice(0, 30).map((n) => `<div class="row"><span>${esc(n)}</span><button type="button" class="linkbtn" data-name="${esc(n)}">View</button><a class="linkbtn" href="${API}reports/${encodeURIComponent(n)}" download>Download</a></div>`).join("") : "";
  box.querySelectorAll("button[data-name]").forEach((b) => { b.onclick = () => openStored(b.dataset.name); });
}

function renderMeasurements() {
  const rows = ["camera", "laser"].filter((k) => st.positions[k]).map((k) => {
    const q = st.positions[k], tr = document.createElement("tr");
    const a = q.advice;
    tr.innerHTML = `<td>${esc(NAMES[k])}</td><td>${esc(q.time)} (${q.frames} frames)</td><td>${q.tilt_deg == null ? "–" : q.tilt_deg.toFixed(2) + "°"}</td>` +
      (a ? `<td class="${a.status === "good" ? "collimated" : "adjust"}">${esc(a.text)}</td>` : `<td>contrast ${fmt(q.quality.contrast, 0)} grey levels</td>`);
    return tr;
  });
  $("mtable").hidden = !rows.length;
  $("mlist").replaceChildren(...rows);
}

function renderJob() {
  const j = st.job, on = active(), pv = st.preview || {};
  const ready = pv.active && pv.state === "running" && pv.laser;
  $("gocam").disabled = $("golas").disabled = on || busyAction || !info.available || !info.gap_ok || !ready;
  $("pvstart").disabled = on || busyAction || !info.available;
  $("pvstop").disabled = on;
  $("stop").hidden = !on;
  $("frames").disabled = on;
  $("gocam").textContent = "Measure: target on the camera window" + (st.positions.camera ? " ✓" : "");
  $("golas").textContent = "Measure: target on the laser window" + (st.positions.laser ? " ✓" : "");
  const prog = $("prog");
  if (!j) { $("jobbox").hidden = true; return; }
  $("jobbox").hidden = false;
  if (j.phase === "capturing") { prog.max = j.target_frames; prog.value = j.frames; }
  else if (j.phase === "starting" || j.phase === "fitting") prog.removeAttribute("value");
  else { prog.max = 1; prog.value = j.phase === "done" ? 1 : 0; }
  const label = j.label ? `${NAMES[j.label] || j.label}: ` : "";
  $("jobmsg").textContent = label + (j.phase === "capturing" ? `${j.message} (${j.frames} of ${j.target_frames})` : j.message || "");
  $("jobmsg").className = j.phase === "error" ? "bad" : "muted";
}

function renderResult(positions, r, readonly) {
  $("resultcard").hidden = !r;
  if (!r) return;
  $("apply").hidden = $("again").hidden = $("note2").parentElement.hidden = !!readonly;
  $("applymsg").hidden = !!readonly;
  const path = r.path_length_mm != null ? r.path_length_mm : r.gap_mm + (r.target_mm != null ? r.target_mm : 3.0);
  const tmm = r.target_mm != null ? r.target_mm : 3.0;
  const unc = r.err_mm != null ? ` ± ${r.err_mm.toFixed(1)} mm` : "";
  $("verdict").textContent = `Offset ${r.offset_mm.toFixed(1)} mm${unc}`;
  const items = [...r.warnings.map((w) => [w, true]), ...["camera", "laser"].flatMap((k) => {
    const q = positions[k];
    if (!q) return [];
    return [...(q.warnings || []).map((w) => [`${NAMES[k]}: ${w}`, true]), ...(q.advice ? [[`${NAMES[k]}: ${q.advice.text}`, q.advice.status !== "good"]] : [])];
  })];
  $("warns").replaceChildren(...items.map(([w, bad]) => { const li = document.createElement("li"); li.textContent = w; li.className = bad ? "bad" : "muted"; return li; }));
  const rows = [
    ["Offset (target on the camera window)", `${r.offset_mm.toFixed(2)} mm`],
    ["Error", `${fmt(r.err_mm, 2)} mm: fit ${fmt(r.err_fit_mm, 2)} mm and an allowance for the pixel size and wavelength ${fmt(r.err_scale_mm, 2)} mm`],
    ["Laser-window position", `${(r.offset_mm + r.gap_mm).toFixed(2)} mm from the sensor (the path length ${path} mm less the target's ${tmm} mm thickness: its flush side faces the camera at both windows)`],
    ["Slit pitch fitted", `${r.pitches_mm[0].toFixed(4)} mm (camera window), ${r.pitches_mm[1].toFixed(4)} mm (laser window)`],
    ["Fit left over", ["camera", "laser"].map((k, i) => { const c = positions[k] ? positions[k].quality.contrast : null; return `${r.rms[i].toFixed(1)} grey levels` + (c ? ` (${(100 * r.rms[i] / c).toFixed(0)} % of the pattern's contrast)` : ""); }).join(", ")],
    ["Assumed", `wavelength ${r.wavelength_nm} nm, pixel ${r.pixel_um} µm; fitted in ${r.fit_s} s, ${r.time}`],
  ];
  $("nums").replaceChildren(...rows.flatMap(([a, b]) => { const dt = document.createElement("dt"), dd = document.createElement("dd"); dt.textContent = a; dd.textContent = b; return [dt, dd]; }));
  $("apply").disabled = busyAction || (st && active());
  plotChi(r);
  plotProfiles(r, positions);
}

function renderPreview() {
  const p = st.preview || {}, f = p.frame, wrap = $("pvwrap");
  $("pvstart").hidden = !!p.active;
  $("pvstop").hidden = !p.active;
  $("pvmsg").textContent = p.active ? (p.state === "running" ? `Live: ${fmt(p.fps, 1)} frames per second` : "Starting the camera and the laser") : (p.message || "Not running: a measurement needs it");
  wrap.hidden = !f;
  if (!f) { $("pvtext").textContent = ""; return; }
  const src = `${API}preview.png?id=${f.id}`;
  if ($("pvimg").getAttribute("src") !== src) $("pvimg").src = src;
  $("sl1").style.left = `${f.lines[0] * 100}%`;
  $("sl2").style.left = `${f.lines[1] * 100}%`;
  wrap.style.opacity = p.active ? "1" : "0.55";
  const t = f.tilt_deg == null ? "rotation not measurable" : `pattern rotated ${f.tilt_deg >= 0 ? "+" : "−"}${Math.abs(f.tilt_deg).toFixed(2)}°`;
  $("pvtext").textContent = (p.active ? "" : `Preview stopped (last frame ${f.time}). `) + `Grey levels ${fmt(f.lo, 0)} to ${fmt(f.hi, 0)} of 255 as recorded (not stretched); ${t}. ` +
    "The two slits should lie on the lines (pink: left slit, blue: right slit) with their edges parallel to them: hold the target square to the window and press it flat on the window, then measure.";
}

function render() {
  if (viewing) return;
  renderFacts();
  renderMeasurements();
  renderJob();
  renderResult(st.positions, st.result, false);
  const j = st.job;
  if (j && j.phase === "error") say(j.error, true);
  else if (j && j.phase === "done" && !busyAction) say(j.message);
  renderPreview();
}

// ---- actions ---------------------------------------------------------------------------------------------------------------------------------
async function refresh() {
  try { st = await call("GET", "status"); render(); } catch (e) { say(e.message, true); }
  schedule();
}

function schedule() {
  clearTimeout(timer);
  timer = setTimeout(refresh, st && st.preview && st.preview.active ? 400 : active() ? 700 : 4000);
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

async function simple(action, body, after) {
  try { const r = await call("POST", action, body); if (r.status) st = r.status; if (after) after(r); render(); } catch (e) { say(e.message, true); }
}

async function previewStart() {
  if (!await armLaser()) return;
  busyAction = true;
  say("");
  await simple("preview-start", {});
  busyAction = false;
  refresh();
}

async function measure(position) {
  if (!await armLaser()) return;
  busyAction = true;
  say("");
  await simple("measure", { position, frames: parseInt($("frames").value, 10) });
  busyAction = false;
  refresh();
}

async function apply() {
  busyAction = true;
  $("applymsg").textContent = "";
  try {
    const r = await call("POST", "apply", { note: $("note2").value });
    st = r.status;
    info = await call("GET", "info");
    $("applymsg").textContent = `Saved: ${r.offset.offset_mm} mm. It is written into every image from the next start of sampling (report ${r.name}).`;
    render();
  } catch (e) { $("applymsg").textContent = e.message; }
  busyAction = false;
}

// ---- the exposure advice, worked out again for a saved report (the same rules as exposure_advice() in web/offset.py, whose numbers come with /info) -----------------------------
const g6 = (x) => String(+Number(x).toPrecision(6));
function exposureAdvice(q, pulse, duty, c) {
  const plo = c.pulse_limits_us[0], phi = c.pulse_limits_us[1], dlo = c.duty_floor_percent, dhi = c.duty_max_percent;
  const contrast = q.contrast, top = q.level_hi || 0, sat = q.saturated_pct;
  const known = pulse != null && duty != null && duty > 0;
  const pul = (w) => +Math.min(Math.max(Math.round(w / c.pulse_step_us) * c.pulse_step_us, plo), phi).toFixed(2);
  const brighter = (f) => { const d = Math.min(duty * f, dhi), left = f * duty / d; return [Math.round(d), left > 1.02 ? pul(pulse * left) : pulse]; };
  const dimmer = (f) => { const w = pul(pulse * f), left = f * pulse / w; return [left < 0.98 ? Math.round(Math.max(duty * left, dlo)) : duty, w]; };
  const change = (d, w) => [d !== duty ? `the laser current to about ${g6(d)} %` : null, w !== pulse ? `the pulse width to about ${g6(w)} us` : null].filter(Boolean).join(" and ");
  const now = known ? ` (now ${g6(duty)} % and ${g6(pulse)} us)` : "";
  const out = (status, d, w, text) => ({ status, duty_percent: d, pulse_us: w, version: c.version, text });
  if (sat > c.saturated_warn_pct || top > c.level_high) {
    const text = `too bright: the brightest parts reach ${top.toFixed(0)} of 255 and ${sat.toFixed(1)} % of the profile is saturated${now}.`;
    if (!known) return out("bright", null, null, text + " Lower the laser pulse width on the Config page, then measure again.");
    const [d, w] = dimmer(c.level_target / Math.max(top, 1));
    const todo = change(d, w);
    return out("bright", d, w, text + (todo ? ` Set ${todo} on the Config page (the pulse first, to keep it short), then measure again.` : " The laser pulse width is already at its minimum: lower the laser current on the Config page."));
  }
  if (contrast < c.contrast_good) {
    const text = `dim: the pattern varies by only ${contrast.toFixed(0)} grey levels (${c.contrast_good.toFixed(0)} or more is good)${now}.`;
    if (!known) return out("dim", null, null, text + " Raise the laser current or pulse width on the Config page, then measure again.");
    const [d, w] = brighter(Math.min(c.contrast_target / Math.max(contrast, 1), 4));
    if (d === duty && w === pulse) return out("dim", null, null, text + " The laser current and pulse width are already at their limits: check the target's position and the laser's aim.");
    return out("dim", d, w, text + ` Set ${change(d, w)} on the Config page (the current first, to keep the pulse short), then measure again.`);
  }
  let text = `good: the pattern varies by ${contrast.toFixed(0)} grey levels and the brightest parts reach ${top.toFixed(0)} of 255; the laser settings${now} suit.`;
  let d = null, w = null;
  if (known && duty < dhi * 0.8) {
    d = dhi; w = pul(pulse / (dhi / duty));
    if (w < pulse - 1e-9) text += ` For less blur, the same brightness comes from ${change(d, w)} (full current, shorter pulse).`; else { d = null; w = null; }
  }
  return out("good", d, w, text);
}

function percentile(values, p) {
  const v = [...values].sort((a, b) => a - b), k = (v.length - 1) * p / 100, i = Math.floor(k);
  return v[i] + (v[Math.min(i + 1, v.length - 1)] - v[i]) * (k - i);
}

// a saved report's positions with advice of the present version (made again from the stored profile and laser settings when the report has none or an older one); true if any was made again
function refreshAdvice(positions) {
  let again = false;
  const c = info && info.advice;
  if (!c) return false;
  for (const k of ["camera", "laser"]) {
    const q = positions[k];
    if (!q || (q.advice && q.advice.version === c.version)) continue;
    const quality = Object.assign({}, q.quality, { level_hi: q.quality.level_hi != null ? q.quality.level_hi : percentile(q.profile, 95) });
    const l = q.laser || {};
    q.advice = exposureAdvice(quality, l.pulse_us, l.duty_percent, c);
    if (!q.laser) q.advice.text += " (The laser settings were not recorded with this report, so none can be suggested.)";
    again = true;
  }
  return again;
}

// the "does not match the fit well" warnings of a saved report judged by the present rule (a fraction of each pattern's contrast, as web/offset.py does), in place of any made by an older one
function refreshFitWarnings(doc) {
  const c = info && info.advice, r = doc.result;
  if (!c || !r || !r.warnings || !r.rms) return false;
  const mine = /does not match the fit well \(the fit leaves/, older = /does not match the fit well \(/;
  const kept = r.warnings.filter((w) => !older.test(w));
  const fresh = [];
  ["camera", "laser"].forEach((k, i) => {
    const q = doc.positions[k], contrast = q && q.quality ? q.quality.contrast : 0;
    if (contrast > 0 && r.rms[i] > c.rms_warn_fraction * contrast) fresh.push(`the pattern on the ${k} window does not match the fit well (the fit leaves ${(100 * r.rms[i] / contrast).toFixed(0)} % of the pattern's variation unexplained)`);
  });
  const changed = r.warnings.some((w) => older.test(w) && !mine.test(w));
  r.warnings = kept.concat(fresh);
  return changed;
}

// ---- a saved report, shown without the camera ---------------------------------------------------------------------------------------------
function openReport(doc, name) {
  if (!doc || !doc.result || !doc.positions) throw new Error("this is not an offset report");
  viewing = { doc, name };
  let again = refreshAdvice(doc.positions);
  again = refreshFitWarnings(doc) || again;
  const o = doc.offset || {};
  $("viewinfo").textContent = `${name}: saved ${doc.saved || "?"}` + (doc.note ? `, note: ${doc.note}` : "") + (o.offset_mm != null ? `, offset kept: ${o.offset_mm} mm` : "") + "." + (again ? " The exposure advice was worked out again from the stored patterns." : "");
  $("viewbanner").hidden = false;
  for (const id of ["intro", "measure"]) $(id).hidden = true;
  renderResult(doc.positions, doc.result, true);
  window.scrollTo(0, 0);
}

function closeReport() {
  viewing = null;
  $("viewbanner").hidden = true;
  for (const id of ["intro", "measure"]) $(id).hidden = false;
  render();
  $("resultcard").hidden = !(st && st.result);
}

async function openStored(name) {
  $("openmsg").textContent = "";
  try {
    const r = await fetch(`${API}reports/${encodeURIComponent(name)}`, { cache: "no-store" });
    if (!r.ok) throw new Error(`the instrument answered ${r.status}`);
    openReport(await r.json(), name);
  } catch (e) { $("openmsg").textContent = e.message; $("openmsg").className = "bad"; }
}

async function openFile(file) {
  $("openmsg").textContent = "";
  try { openReport(JSON.parse(await file.text()), file.name); } catch (e) { $("openmsg").textContent = `${file.name} could not be opened: ${e.message}`; $("openmsg").className = "bad"; }
}

async function start() {
  try { info = await call("GET", "info"); } catch (e) { say(e.message, true); return; }
  $("frames").value = info.frames;
  if (!info.available) say(info.reason || "The offset needs numpy and scipy on the instrument.", true);
  $("pvstart").onclick = previewStart;
  $("pvstop").onclick = () => simple("preview-stop", {});
  $("gocam").onclick = () => measure("camera");
  $("golas").onclick = () => measure("laser");
  $("stop").onclick = () => simple("cancel", {});
  $("again").onclick = () => simple("reset", {}, () => { $("applymsg").textContent = ""; });
  $("apply").onclick = apply;
  $("viewclose").onclick = closeReport;
  $("viewprint").onclick = () => window.print();
  $("openfile").onchange = (e) => { if (e.target.files[0]) openFile(e.target.files[0]); e.target.value = ""; };
  $("clear").onclick = async () => { await simple("clear", {}); info = await call("GET", "info"); refresh(); };
  refresh();
}
brand("offset");
start();
