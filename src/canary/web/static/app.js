// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The status page. common.js (loaded first) has $ and brand().

const POLL_MS = 3000;
const CLOCK_WARN_S = 10;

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
  if (st.pmic_irq === "dead") {  // the PMIC interrupt thread crashed at boot (issue #39): the reed switch will not shut it down
    out.push(["Reed switch", "not working on this boot (a PMIC interrupt fault); reboot the instrument. Shutting down from this page still works.", true]);
  }
  if (s.paused) {  // the camera is running (a capture or the live preview): the sensors are not read, which is not a fault
    out.push(["Pressure", "not provided while the camera is running"]);
    out.push(["Temperature", "not provided while the camera is running"]);
  } else {
    out.push(["Pressure", fmtNum(s.pressure_dbar, 2, "dbar") + src, s.pressure_dbar == null]);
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
  showAcquisition(st);
  showWifi(st);
  showPower(st);
}

let shuttingDown = false;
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
    if (!shuttingDown) $("conn").hidden = false;   // after a shutdown the loss of the connection is expected
  }
}

// ---- sampling: the acquisition service at one of the selectable rates (issue #31) ----------------------------------------
const RATES_HZ = [5, 1, 0.5, 0.1];
let acqBusy = false;
let chosenRate = 5;

function drawRates() {
  const box = $("acqrates");
  if (box.childElementCount) return;
  for (const hz of RATES_HZ) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "rate";
    input.value = String(hz);
    input.checked = hz === chosenRate;
    input.addEventListener("change", () => { chosenRate = hz; });
    const text = document.createElement("span");
    text.textContent = `${hz} Hz`;
    const est = document.createElement("span");
    est.className = "est";
    est.dataset.hz = String(hz);
    label.append(input, text, est);
    box.append(label);
  }
}

function showAcquisition(st) {
  drawRates();
  $("acqcard").hidden = false;
  const svc = st.acquisition_service || {}, a = st.acquisition || {};
  const byService = svc.rate_hz != null;
  for (const el of $("acqrates").querySelectorAll(".est")) {
    const r = ((st.capacity || {}).rates || []).find((x) => String(x.hz) === el.dataset.hz);
    el.textContent = r && r.seconds > 0 ? `(about ${fmtDuration(r.seconds)} of space)` : "";
  }
  for (const input of $("acqrates").querySelectorAll("input")) input.disabled = !!a.running || acqBusy;
  $("acqstart").hidden = !!a.running;
  $("acqstop").hidden = !a.running || !byService;
  $("acqstart").disabled = acqBusy || !svc.installed || !!st.camera_busy;
  $("acqstop").disabled = acqBusy;
  $("acqnote").textContent = !svc.installed ? "Sampling cannot be started from this page on this instrument (the acquisition service is not installed: src/acquisition/install.sh)."
    : a.running ? (byService ? `Sampling at ${svc.rate_hz} Hz: ${a.frames} frames so far. Stopping keeps them.`
                             : "Sampling was started outside the web interface; stop it where it was started.")
    : st.camera_busy ? `The camera is in use by ${a.holder || "another process"}, so sampling cannot start.`
    : "Choose a rate. Frames are written to a new run, listed on the Data page.";
}

async function acquisitionCall(action, body) {
  const msg = $("acqmsg");
  acqBusy = true;
  msg.className = "";
  msg.textContent = action === "start" ? "Starting… the camera takes a few seconds." : "Stopping…";
  if (lastStatus) showAcquisition(lastStatus);
  try {
    const r = await fetch("/api/acquisition/" + action, { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                                         body: JSON.stringify(body || {}) });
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
$("acqstart").addEventListener("click", () => acquisitionCall("start", { rate_hz: chosenRate }));
$("acqstop").addEventListener("click", () => acquisitionCall("stop"));

// ---- WiFi settings: the root helper applies the change and restarts the access point (src/wifi) ----------------------------
let wifiChanging = false;

function showWifi(st) {
  if (wifiChanging) return;
  $("wificard").hidden = false;
  const ok = !!st.wifi_change;
  $("wifiform").hidden = !ok;
  if (!ok && !$("wifimsg").textContent) $("wifimsg").textContent = "The WiFi settings cannot be changed from the page on this instrument (src/wifi/install.sh).";
  else if (ok && $("wifimsg").textContent.startsWith("The WiFi settings cannot")) $("wifimsg").textContent = "";
}

function wifiFormState() {
  const ssid = $("wifissid").value, pass = $("wifipass").value, rep = $("wifirepeat").value;
  let problem = "";
  if (!ssid && !pass) problem = "";
  else if (ssid && (ssid.length > 32 || !/^[\x20-\x7e]+$/.test(ssid))) problem = "The network name must be 1 to 32 printable ASCII characters.";
  else if (pass && (pass.length < 8 || pass.length > 63 || !/^[\x20-\x7e]+$/.test(pass))) problem = "The passphrase must be 8 to 63 printable ASCII characters.";
  else if (pass && pass !== rep) problem = pass && rep ? "The two passphrases are not the same." : "";
  $("wifigo").disabled = wifiChanging || !(ssid || pass) || !!problem || (!!pass && pass !== rep);
  if (!wifiChanging) { $("wifimsg").className = problem ? "bad" : ""; $("wifimsg").textContent = problem; }
}

async function changeWifi() {
  const ssid = $("wifissid").value, pass = $("wifipass").value;
  const what = [ssid && `the network name to "${ssid}"`, pass && "the passphrase"].filter(Boolean).join(" and ");
  if (!confirm(`Change ${what}? The WiFi restarts and every device is disconnected.`)) return;
  const msg = $("wifimsg");
  wifiChanging = true;
  $("wifigo").disabled = true;
  msg.className = "";
  msg.textContent = "Sending the request…";
  try {
    const r = await fetch("/api/wifi", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                          body: JSON.stringify({ ssid, passphrase: pass, repeat: $("wifirepeat").value }) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    $("wifiform").hidden = true;
    $("wifipass").value = $("wifirepeat").value = "";
    msg.textContent = "The WiFi is restarting with the new settings. This page will lose the connection: join the network again" +
      (ssid ? ` ("${ssid}")` : "") + " with the new settings, then reload.";
  } catch (e) {
    wifiChanging = false;
    wifiFormState();
    msg.className = "bad";
    msg.textContent = `Not changed: ${e.message}`;
  }
}

for (const id of ["wifissid", "wifipass", "wifirepeat"]) $(id).addEventListener("input", wifiFormState);
$("wifishow").addEventListener("change", () => { $("wifipass").type = $("wifirepeat").type = $("wifishow").checked ? "text" : "password"; });
$("wifigo").addEventListener("click", changeWifi);

// ---- shutting the instrument down: a typed confirmation, then the instrument stops what it is doing and powers off ----
const SHUTDOWN_WORD = "shutdown";

function showPower(st) {
  if (shuttingDown) return;
  $("powercard").hidden = false;
  $("shutdown").disabled = !st.can_shutdown;
  if (!st.can_shutdown) $("shutmsg").textContent = "This instrument is not set up to be shut down from the page (src/power/install.sh).";
  else if ($("shutmsg").textContent.startsWith("This instrument is not set up")) $("shutmsg").textContent = "";
}

function openShutdown() {
  const st = lastStatus || {};
  const a = st.acquisition || {};
  $("shutwarn").textContent = "This powers the instrument off. The WiFi goes away, and it can only be woken again with a magnet tap on the reed switch, " +
    "so only do this if you can reach it." +
    (a.running ? " The acquisition that is running is stopped cleanly and its frames are kept."
      : st.camera_busy ? " The camera is in use and is stopped cleanly." : "");
  $("shutconfirm").hidden = false;
  $("shutdown").hidden = true;
  $("shuttext").value = "";
  $("shutgo").disabled = true;
  $("shuttext").focus();
}

function closeShutdown() {
  $("shutconfirm").hidden = true;
  $("shutdown").hidden = false;
  $("shuttext").value = "";
}

async function shutdown() {
  const msg = $("shutmsg");
  $("shutgo").disabled = true;
  msg.className = "";
  msg.textContent = "Sending the request…";
  try {
    const r = await fetch("/api/shutdown", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                              body: JSON.stringify({ confirm: $("shuttext").value }) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    shuttingDown = true;
    closeShutdown();
    $("shutdown").hidden = true;
    $("conn").hidden = true;
    msg.textContent = "The instrument is shutting down. This page will lose the connection. Wake it with a magnet tap on the reed switch (about 0.6 s).";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not shut down: ${e.message}`;
    $("shutgo").disabled = $("shuttext").value.trim().toLowerCase() !== SHUTDOWN_WORD;
  }
}

$("shutdown").addEventListener("click", openShutdown);
$("shutcancel").addEventListener("click", closeShutdown);
$("shuttext").addEventListener("input", () => { $("shutgo").disabled = $("shuttext").value.trim().toLowerCase() !== SHUTDOWN_WORD; });
$("shutgo").addEventListener("click", shutdown);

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
// a connection that was moved here (another one started the live camera) is told why
try {
  const moved = sessionStorage.getItem("canary.notice");
  if (moved) { $("moved").textContent = moved; $("moved").hidden = false; sessionStorage.removeItem("canary.notice"); }
} catch (e) { /* no notice */ }
brand();
document.addEventListener("visibilitychange", poll);
poll();
setInterval(poll, POLL_MS);
