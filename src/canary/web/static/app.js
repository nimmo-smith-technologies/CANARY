// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";

const POLL_MS = 3000;
const CLOCK_WARN_S = 10;
const $ = (id) => document.getElementById(id);

function fmtDuration(s) {
  if (s == null) return "unknown";
  s = Math.round(s);
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  return `${m} min ${s % 60} s`;
}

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
  if (st.disk) out.push(["Storage free", `${(st.disk.free_mb / 1024).toFixed(1)} of ${(st.disk.total_mb / 1024).toFixed(1)} GB`]);
  const s = st.sensors || {};
  const src = s.source === "acquisition" ? " (from the running acquisition)" : "";
  out.push(["Pressure", fmtNum(s.pressure_dbar, 2, "dbar") + src, s.pressure_dbar == null]);
  out.push(["Temperature", fmtNum(s.temperature_c, 1, "°C") + src, s.temperature_c == null]);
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
  const note = $("notice");
  note.hidden = diff <= CLOCK_WARN_S;
  if (!note.hidden) note.textContent = `The instrument's clock and this device's clock differ by ${fmtDuration(diff)}. One of them is wrong.`;
  $("capture").disabled = busy || st.camera_busy;
}

let busy = false;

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

function showCapture(meta) {
  const img = $("img");
  img.src = `/api/capture/latest.png?t=${Date.now()}`;
  $("fig").hidden = false;
  const bits = [meta.captured_utc.replace("T", " ").replace("Z", " UTC")];
  if (meta.system_id) bits.push(meta.system_id);
  if (meta.pressure_dbar != null) bits.push(`${meta.pressure_dbar.toFixed(2)} dbar`);
  if (meta.temperature_c != null) bits.push(`${meta.temperature_c.toFixed(1)} °C`);
  bits.push(`laser ${meta.laser}`);
  $("caption").textContent = bits.join(" · ");
}

async function capture() {
  const btn = $("capture"), msg = $("capmsg");
  busy = true;
  btn.disabled = true;
  msg.className = "";
  msg.textContent = "Capturing… this takes a few seconds.";
  try {
    const r = await fetch("/api/capture", { method: "POST", headers: { "X-CANARY": "1" } });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    showCapture(body.meta);
    msg.textContent = "Done.";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Capture failed: ${e.message}`;
  } finally {
    busy = false;
    btn.disabled = false;
    poll();
  }
}

async function brand() {
  try {
    const r = await fetch("/api/branding", { cache: "no-store" });
    if (!r.ok) return;
    const b = await r.json();
    document.title = b.title;
    const h = $("brand");
    if (b.logo) {
      const img = document.createElement("img");
      img.src = "/logo.svg";
      img.alt = b.title;
      if (b.logo === "default") {
        // the CANARY artwork is 480 x 112 and fills only part of that: see style.css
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

$("capture").addEventListener("click", capture);
brand();
document.addEventListener("visibilitychange", poll);
poll();
setInterval(poll, POLL_MS);
