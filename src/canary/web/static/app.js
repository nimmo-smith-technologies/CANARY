// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The status page: the instrument's state, and the Sampling panel that starts and stops sampling (the settings are on the Config page).
// common.js (loaded first) has $, brand() and fmtDuration().

const POLL_MS = 3000;
const CLOCK_WARN_S = 10;
const BOARD_WARM_C = 40;  // above this the board is warm (amber)
const BOARD_HOT_C = 50;   // above this it is hot (red); the cell is rated to 60 °C on discharge

function fmtNum(v, digits, unit) {
  return v == null ? "not available" : `${v.toFixed(digits)} ${unit}`;
}

function rows(st) {
  const out = [];
  out.push(["Instrument", st.system_id ? `${st.system_id} (${st.hostname})` : `ID not set (${st.system_id_problem || "unknown"})`,
            !st.system_id]);
  out.push(["Time (UTC)", st.time_utc.replace("T", " ").replace("Z", "")]);
  out.push(["Running for", fmtDuration(st.uptime_s)]);
  if (st.battery_mv == null) out.push(["Battery", `not available${st.battery_error ? " (" + st.battery_error + ")" : ""}`, true]);
  else out.push(["Battery", `${(st.battery_mv / 1000).toFixed(2)} V`, st.battery_mv < 3600]);
  if (st.board_temp_c == null) out.push(["Board temperature (RTC)", `not available${st.board_temp_error ? " (" + st.board_temp_error + ")" : ""}`, true]);
  else {
    const t = st.board_temp_c;
    out.push(["Board temperature (RTC)", `${t.toFixed(2)} °C` + (t >= BOARD_HOT_C ? " (hot)" : t >= BOARD_WARM_C ? " (warm)" : ""),
              t >= BOARD_HOT_C ? true : t >= BOARD_WARM_C ? "caution" : "ok"]);
  }
  const th = st.thermal;  // the docked-sampling temperature guard (thermal.py)
  if (th && th.blocked) out.push(["Temperature limit", `sampling not allowed: ${th.reason}`, true]);
  else if (th && th.applies) out.push(["Temperature limit", `sampling allowed while the board is below ${th.stop_c} °C (docked, the cell below 4.15 V)`, th.board_c != null && th.board_c >= th.resume_c ? "caution" : false]);
  else if (th) out.push(["Temperature limit", `none now (${th.docked === false ? "not docked" : "the cell is full"})`]);
  if (st.disk) out.push(["Storage free", `${(st.disk.free_bytes / 1e9).toFixed(1)} of ${(st.disk.total_bytes / 1e9).toFixed(1)} GB`]);
  const s = st.sensors || {};
  const src = s.source === "acquisition" ? " (from the running acquisition)" : "";
  if (st.pmic_irq === "dead") {  // the PMIC interrupt thread crashed at boot (issue #39): the reed switch will not shut it down
    out.push(["Reed switch", "not working on this boot (a PMIC interrupt fault); reboot the instrument. Shutting down from the Config page still works.", true]);
  }
  if (s.paused) {  // the camera is running (a capture or the live preview): the sensors are not read, which is not a fault
    out.push(["Absolute pressure", "not provided while the camera is running"]);
    out.push(["Temperature", "not provided while the camera is running"]);
  } else {
    out.push(["Absolute pressure", fmtNum(s.pressure_dbar, 2, "dbar") + src, s.pressure_dbar == null]);
    out.push(["Temperature", fmtNum(s.temperature_c, 1, "°C") + src, s.temperature_c == null]);
  }
  if (st.wifi) out.push(["WiFi", `${st.wifi.ssid}, ${st.wifi.clients} connected`]);
  return out;
}

// ---- the Sampling panel: what a run will use, the space it has, and the start and stop buttons ----------------------------------------
let acqBusy = false;
let lastStatus = null;

function samplingRows(st) {
  const out = [];
  const sp = st.sampling || {}, aux = sp.aux || {};
  if (sp.rate_hz != null) out.push(["Sampling rate", `${sp.rate_hz} Hz`]);
  out.push(["Path length", aux.path_length_mm != null ? `${aux.path_length_mm} mm (the spine fitted)` : "not set"]);
  out.push(["Offset", aux.offset_mm != null ? `${aux.offset_mm} mm (measured on the Offset page)` : "not measured (the Offset page measures it)"]);
  out.push(["Refractive index", aux.refractive_index != null ? `${aux.refractive_index} (of the sample medium)` : "not set"]);
  out.push(["Station ID", aux.station_id || "not set"]);
  if (aux.note) out.push(["Note", aux.note]);
  return out;
}

// the space left and the run in progress, shown under the explanation
function capacityRows(st) {
  const out = [];
  const c = st.capacity, a = st.acquisition || {};
  if (c) {
    out.push(["Images that fit", c.frames > 0
      ? `about ${c.frames.toLocaleString()} (${(c.frame_bytes / 1e6).toFixed(2)} MB each; ${(c.reserve_bytes / 1e9).toFixed(1)} GB is kept free)`
      : "none: the free space is at the reserve", c.frames === 0]);
    out.push([c.running ? `Time left at ${c.rate_hz} Hz` : `Run time at ${c.rate_hz} Hz`, c.frames > 0 ? fmtDuration(c.seconds) : "none", c.seconds < 900]);
  }
  if (a.running) out.push(["Running", `${framesText(a.frames)}, ${(a.rate_hz || 0).toFixed(2)} Hz` + (a.recoveries ? `, ${a.recoveries} recoveries` : "") +
                           (a.stale ? " (no update for a while)" : ""), !!a.stale]);
  return out;
}

function fillList(dl, rows) {
  dl.replaceChildren();
  for (const [label, value, bad] of rows) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value;
    if (bad) dd.className = "bad";
    dl.append(dt, dd);
  }
}

function showSampling(st) {
  lastStatus = st;
  $("acqcard").hidden = false;
  fillList($("sampling"), samplingRows(st));
  fillList($("capacity"), capacityRows(st));
  const svc = st.acquisition_service || {}, a = st.acquisition || {};
  const byService = svc.rate_hz != null;
  $("acqstart").hidden = !!a.running;
  $("acqstop").hidden = !a.running || !byService;
  $("acqstart").disabled = acqBusy || !svc.installed || !!st.camera_busy;
  $("acqstop").disabled = acqBusy;
  $("acqnote").textContent = !svc.installed ? "Sampling cannot be started from this page on this instrument (the acquisition service is not installed: src/acquisition/install.sh)."
    : a.running ? (byService ? "Stopping keeps the frames written so far." : "Sampling was started outside the web interface; stop it where it was started.")
    : st.camera_busy ? `The camera is in use by ${a.holder || "another process"}, so sampling cannot start.`
    : "Frames are written to a new run, listed on the Data page.";
}

async function acquisitionCall(action) {
  const msg = $("acqmsg");
  acqBusy = true;
  msg.className = "";
  msg.textContent = action === "start" ? "Starting… the camera takes a few seconds." : "Stopping…";
  if (lastStatus) showSampling(lastStatus);
  try {
    const r = await fetch("/api/acquisition/" + action, { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" }, body: "{}" });
    const out = await r.json();
    if (!r.ok || !out.ok) throw new Error(out.error || `status ${r.status}`);
    msg.textContent = out.message;
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not done: ${e.message}`;
  } finally {
    acqBusy = false;
    poll();
  }
}
$("acqstart").addEventListener("click", () => acquisitionCall("start"));
$("acqstop").addEventListener("click", () => acquisitionCall("stop"));

function showStatus(st) {
  showSampling(st);
  $("loading").hidden = true;
  $("conn").hidden = true;
  const dl = $("status");
  dl.replaceChildren();
  for (const [label, value, bad] of rows(st)) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value;
    if (bad) dd.className = bad === true ? "bad" : bad;
    dl.append(dt, dd);
  }
  const diff = Math.abs(st.time_unix - Date.now() / 1000);
  $("clockbox").hidden = diff <= CLOCK_WARN_S;
  $("clocknote").textContent = `The instrument's clock and this device's clock differ by ${fmtDuration(diff)}. One of them is wrong.`;
}

async function poll() {
  if (document.hidden) return;
  try {
    const r = await fetch("/api/status", { cache: "no-store" });
    if (!r.ok) throw new Error(`status ${r.status}`);
    showStatus(await r.json());
  } catch (e) {
    $("conn").hidden = false;
  }
}

// a connection that was moved here (another one started the live camera) is told why
try {
  const moved = sessionStorage.getItem("canary.notice");
  if (moved) { $("moved").textContent = moved; $("moved").hidden = false; sessionStorage.removeItem("canary.notice"); }
} catch (e) { /* no notice */ }
brand();
document.addEventListener("visibilitychange", poll);
poll();
setInterval(poll, POLL_MS);
