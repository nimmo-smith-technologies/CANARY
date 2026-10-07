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
    if (label === "Time (UTC)") {
      // always available, so the clock can be set deliberately (before a deployment, say)
      const link = document.createElement("button");
      link.type = "button";
      link.className = "linkbtn";
      link.id = "setclock-link";
      link.textContent = "Set clock…";
      link.setAttribute("aria-label", "Set the instrument clock from this device");
      link.disabled = settingClock || st.camera_busy;
      link.title = st.camera_busy ? "The clock cannot be changed while the camera is in use" : "";
      link.addEventListener("click", setClock);
      dd.append(" ", link);
    }
    dl.append(dt, dd);
  }
  lastStatus = st;
  const diff = Math.abs(st.time_unix - Date.now() / 1000);
  const showing = diff > CLOCK_WARN_S || Date.now() < clockMsgUntil;
  $("clockbox").hidden = !showing;
  if (diff > CLOCK_WARN_S) {
    $("clocknote").textContent = `The instrument's clock and this device's clock differ by ${fmtDuration(diff)}. One of them is wrong.` +
      (st.camera_busy ? " The clock cannot be changed while the camera is in use." : "");
  } else {
    $("clocknote").textContent = "The instrument's clock and this device's clock agree.";
  }
  $("setclock").disabled = settingClock || st.camera_busy;
  $("capture").disabled = busy || st.camera_busy;
}

let busy = false;
let settingClock = false;
let clockMsgUntil = 0;
let lastStatus = null;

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

const PART_FRAMES = 2000;

function fmtBytes(b) {
  if (b >= 1e9) return `${(b / 1e9).toFixed(1)} GB`;
  if (b >= 1e6) return `${(b / 1e6).toFixed(0)} MB`;
  return `${Math.max(1, Math.round(b / 1e3))} kB`;
}

function runLabel(name) {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})$/.exec(name);
  return m ? `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}:${m[6]} UTC` : name;
}

function link(label, href) {
  const a = document.createElement("a");
  a.href = href;
  a.textContent = label;
  a.setAttribute("download", "");
  return a;
}

function downloadLinks(run) {
  const wrap = document.createElement("div");
  wrap.className = "runlinks";
  const base = `/download/${encodeURIComponent(run.name)}.zip`;
  if (run.frames <= PART_FRAMES) {
    wrap.append(link("Download zip", base));
    return wrap;
  }
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = `Download in ${Math.ceil(run.frames / PART_FRAMES)} parts`;
  const list = document.createElement("div");
  for (let start = 0; start < run.frames; start += PART_FRAMES) {
    const end = Math.min(start + PART_FRAMES, run.frames) - 1;
    list.append(link(`Frames ${start}\u2013${end}`, `${base}?from=${start}&to=${end}`));
  }
  details.append(summary, list);
  wrap.append(details);
  return wrap;
}

function showRuns(d) {
  const box = $("runs");
  const open = new Set([...box.querySelectorAll("details[open]")].map((e) => e.closest(".run").dataset.name));
  box.replaceChildren();
  $("datanote").textContent = d.paused
    ? `Downloads are paused while the camera is in use by ${d.paused}, so that frames are not dropped.`
    : (d.runs.length ? "Zip files are compressed while they download." : "No data has been recorded yet.");
  for (const run of d.runs) {
    const row = document.createElement("div");
    row.className = "run";
    row.dataset.name = run.name;
    const head = document.createElement("div");
    head.className = "runhead";
    head.textContent = runLabel(run.name) + (run.active ? " (recording)" : "");
    const meta = document.createElement("div");
    meta.className = "runmeta";
    meta.textContent = `${run.frames.toLocaleString()} frames, ${fmtBytes(run.bytes)}`;
    row.append(head, meta);
    if (run.frames > 0 && !d.paused) {
      const links = downloadLinks(run);
      const det = links.querySelector("details");
      if (det && open.has(run.name)) det.open = true;
      row.append(links);
    }
    if (!d.paused && !run.active) {
      const del = document.createElement("button");
      del.type = "button";
      del.className = "linkbtn danger";
      del.textContent = "Delete…";
      del.setAttribute("aria-label", `Delete the run ${runLabel(run.name)}`);
      del.addEventListener("click", () => deleteRun(run));
      row.append(del);
    }
    box.append(row);
  }
  const sftp = $("sftpnote");
  sftp.hidden = !d.sftp_user;
  if (d.sftp_user) {
    sftp.replaceChildren("Also by SFTP, read-only: ");
    const code = document.createElement("code");
    code.textContent = `sftp ${d.sftp_user}@${location.hostname}`;
    sftp.append(code);
  }
}

async function deleteRun(run) {
  const msg = $("datamsg");
  if (!confirm(`Delete the run ${runLabel(run.name)}?\n\n${run.frames.toLocaleString()} frames, ${fmtBytes(run.bytes)}.\n\n` +
               "This removes its frames and events log from the instrument and cannot be undone. Download it first if you need it.")) return;
  msg.hidden = false;
  msg.textContent = "Deleting…";
  try {
    const r = await fetch(`/api/runs/${encodeURIComponent(run.name)}`, { method: "DELETE", headers: { "X-CANARY": "1" } });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    msg.textContent = `Deleted ${runLabel(run.name)} (${body.deleted.frames.toLocaleString()} frames, ${fmtBytes(body.deleted.bytes)}).`;
  } catch (e) {
    msg.textContent = `Could not delete: ${e.message}`;
  }
  loadRuns();
}

async function loadRuns() {
  if (document.hidden) return;
  try {
    const r = await fetch("/api/runs", { cache: "no-store" });
    if (r.ok) showRuns(await r.json());
  } catch (e) { /* keep the list that is showing */ }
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

const utcText = (unixSeconds) => new Date(unixSeconds * 1000).toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC");

async function setClock() {
  const msg = $("clockmsg"), btn = $("setclock");
  const instrument = lastStatus ? utcText(lastStatus.time_unix) : "unknown";
  if (!confirm(`Set the instrument's clock to this device's time?\n\nThis device: ${utcText(Date.now() / 1000)}\nInstrument: ${instrument}`)) return;
  settingClock = true;
  btn.disabled = true;
  msg.textContent = "Setting the clock…";
  clockMsgUntil = Date.now() + 20000;
  $("clockbox").hidden = false;
  try {
    const r = await fetch("/api/clock", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                           body: JSON.stringify({ unix_time: Date.now() / 1000 }) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    const res = body.result;
    msg.textContent = res.rtc_error
      ? `Clock set to ${utcText(res.system_after_unix)}, but the real-time clock chip was not updated: ${res.rtc_error}`
      : `Clock set to ${utcText(res.system_after_unix)}; the real-time clock chip was updated.`;
  } catch (e) {
    msg.textContent = `Could not set the clock: ${e.message}`;
  } finally {
    settingClock = false;
    poll();
  }
}

$("setclock").addEventListener("click", setClock);
$("capture").addEventListener("click", capture);
brand();
document.addEventListener("visibilitychange", () => { poll(); loadRuns(); });
poll();
loadRuns();
setInterval(poll, POLL_MS);
setInterval(loadRuns, 15000);
