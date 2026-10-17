// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The status page: read-only (the controls are on the Config page). common.js (loaded first) has $, brand() and fmtDuration().

const POLL_MS = 3000;
const CLOCK_WARN_S = 10;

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
  else out.push(["Battery", `${(st.battery_mv / 1000).toFixed(2)} V`, st.battery_mv < 3500]);
  if (st.disk) out.push(["Storage free", `${(st.disk.free_bytes / 1e9).toFixed(1)} of ${(st.disk.total_bytes / 1e9).toFixed(1)} GB`]);
  const c = st.capacity;
  if (c) {
    const hz = (v) => `${v} Hz`;
    out.push(["Images that fit", c.frames > 0
      ? `about ${c.frames.toLocaleString()} (${(c.frame_bytes / 1e6).toFixed(2)} MB each; ${(c.reserve_bytes / 1e9).toFixed(1)} GB is kept free)`
      : "none: the free space is at the reserve", c.frames === 0]);
    out.push([c.running ? `Time left at ${hz(c.rate_hz)}` : `Run time at ${hz(c.rate_hz)}`,
              c.frames > 0 ? fmtDuration(c.seconds) : "none", c.seconds < 900]);
    const others = c.rates.filter((r) => r.hz !== c.rate_hz);
    if (!c.running && others.length) out.push(["Other rates", others.map((r) => `${hz(r.hz)}: ${r.seconds > 0 ? fmtDuration(r.seconds) : "none"}`).join(" · ")]);
  }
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
  const a = st.acquisition || {};
  if (a.running) out.push(["Acquisition", `running: ${a.frames} frames, ${(a.rate_hz || 0).toFixed(2)} Hz` +
                           (a.recoveries ? `, ${a.recoveries} recoveries` : "") + (a.stale ? " (no update for a while)" : ""), !!a.stale]);
  else if (st.camera_busy) out.push(["Camera", `in use by ${a.holder || "another process"}`]);
  else out.push(["Acquisition", "not running"]);
  if (st.wifi) out.push(["WiFi", `${st.wifi.ssid}, ${st.wifi.clients} connected`]);
  return out;
}

function showStatus(st) {
  $("loading").hidden = true;
  $("conn").hidden = true;
  const dl = $("status");
  dl.replaceChildren();
  for (const [label, value, bad] of rows(st)) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value;
    if (bad) dd.className = "bad";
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
