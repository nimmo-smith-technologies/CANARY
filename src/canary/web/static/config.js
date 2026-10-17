// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The configuration page: power, sampling, sampling at boot, the clock and the WiFi settings. common.js (loaded first) has $,
// brand(), fmtDuration() and utcText().

const POLL_MS = 3000;
let lastStatus = null;
let shuttingDown = false;

async function poll() {
  if (document.hidden) return;
  try {
    const r = await fetch("/api/status", { cache: "no-store" });
    if (!r.ok) throw new Error(`status ${r.status}`);
    $("conn").hidden = true;
    const st = await r.json();
    lastStatus = st;
    showPower(st);
    showAcquisition(st);
    showClock(st);
    showWifi(st);
  } catch (e) {
    if (!shuttingDown && !wifiChanging) $("conn").hidden = false;     // after a shutdown or a WiFi change the loss of the connection is expected
  }
}

const RATES_HZ = [5, 1, 0.5, 0.1];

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

// ---- sampling: the acquisition service at one of the selectable rates (issue #31) ----------------------------------------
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

// ---- the clock: set from this device's time (before a deployment, say) -----------------------------------------------
const CLOCK_WARN_S = 10;
let settingClock = false;

function showClock(st) {
  const diff = st.time_unix - Date.now() / 1000;
  $("clockinst").textContent = utcText(st.time_unix);
  $("clockdev").textContent = utcText(Date.now() / 1000);
  $("clockdiff").textContent = Math.abs(diff) <= CLOCK_WARN_S ? "they agree" : `differ by ${fmtDuration(Math.abs(diff))}: one of them is wrong`;
  $("clockdiff").className = Math.abs(diff) <= CLOCK_WARN_S ? "" : "bad";
  $("setclock").disabled = settingClock || !!st.camera_busy;
  $("clockbusy").hidden = !st.camera_busy;
}

async function setClock() {
  const msg = $("clockmsg"), btn = $("setclock");
  const instrument = lastStatus ? utcText(lastStatus.time_unix) : "unknown";
  if (!confirm(`Set the instrument's clock to this device's time?\n\nThis device: ${utcText(Date.now() / 1000)}\nInstrument: ${instrument}`)) return;
  settingClock = true;
  btn.disabled = true;
  msg.textContent = "Setting the clock…";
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

brand("config");
document.addEventListener("visibilitychange", poll);
poll();
setInterval(poll, POLL_MS);
