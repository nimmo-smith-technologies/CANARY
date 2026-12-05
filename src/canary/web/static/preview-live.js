// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The instrument-only part of the preview page: the live camera (start and stop, the laser confirmation), recording the frames, auto save, the
// background, and the camera-in-use message. It fills in the extension points of `ext` in preview.js (the viewer core, loaded first, which is
// shared with the CANARY-explorer repository); it is not part of that sync.

let live = { active: false, owner: false, state: "stopped", frames: 0, fps: 0, background: { n: 0 } };
src = { kind: "live" };       // the page opens on the live camera until a source has been chosen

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
// closing the page or going to another one lets the camera go (an unreachable page is dropped by the server after 30 s)
window.addEventListener("pagehide", () => {
  if (live.owner) fetch("/api/preview/live/stop", { method: "POST", keepalive: true, headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                                    body: JSON.stringify({ cid }) });
});


// ---- the extension points of the viewer core ----------------------------------------------------------------------
ext.skipRender = () => src.kind === "live" && !(live.owner && live.state === "running");
// a request for the live camera that was already on its way when it was stopped (or ended): nothing to report here, the live status line says why the camera is off
ext.ignoreError = (q, body) => q.get("src") === "live" && /not yours/.test(body.error || "");
ext.lowRes = () => src.kind === "live";
ext.blocked = showBlocked;
ext.paint = drawAutoRegion;
ext.saveTag = (q) => (q.get("src") === "live" && live.background && live.background.state === "done" ? ["bg"] : []);
ext.updateControls = () => { $("livebox").hidden = src.kind !== "live"; };
ext.sourceIndex = () => (src.kind === "live" ? (info && info.aux ? info.aux.refractive_index : null) : undefined);
ext.sourceOffset = () => (src.kind === "live" ? (info && info.aux ? info.aux.offset_mm : null) : undefined);
ext.sourcePath = () => (src.kind === "live" ? (info && info.aux ? info.aux.path_length_mm : null) : undefined);
ext.addSources = (sel) => {
  const lv = document.createElement("option");
  lv.value = "live";
  lv.textContent = "Live camera (bench test)";
  sel.append(lv);
};
ext.preferSource = (options, keep) => (live.owner ? "live" : options.includes(keep) ? keep : (options.length < 2 ? "live" : options[1]));   // the first run if there is one, else the live camera
ext.leaveSource = async (next) => {                       // leaving the live camera: let go of it first
  if (live.owner && next !== "live") {
    await liveCall("stop").catch(() => {});
    for (let i = 0; i < 40 && live.active; i++) { await new Promise((r) => setTimeout(r, 250)); await refreshLive(); }
  }
};
ext.chooseSource = async (v) => {
  if (v !== "live") return false;
  src = { kind: "live" };
  if (!(live.owner && live.state === "running")) blank();   // no image from an earlier source or an earlier session
  return true;
};
ext.afterSource = () => setLive(live);
ext.checkInfo = (i) => {
  if (i.live && i.live.active && !i.live.owner) { moveAway(); return false; }   // somebody else is running the camera
  if (i.live) live = i.live;
  return true;
};
ext.initBlocked = (i) => { if (!(i.live && i.live.owner)) showBlocked(`The preview is not available while the camera is in use by ${i.busy}`); };
ext.started = () => { pollLive(); };
$("src").title = "What to show: the live camera (bench test) or a frame from a recorded run";
