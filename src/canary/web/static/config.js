// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The configuration page: power, the sampling rate, sampling at boot, the image information, the laser and camera settings, the temperature limit, the clock and the WiFi settings. common.js (loaded first) has $,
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
    showRate(st);
    showBoot(st);
    showAux(st);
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

// ---- the sampling rate: one setting, used by Start sampling (Status page) and by sampling at boot ---------------------------------------
let rateSaved = null, rateChosen = null, rateBusy = false;

function drawRates() {
  const box = $("raterates");
  if (box.childElementCount) return;
  for (const hz of RATES_HZ) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "rate";
    input.value = String(hz);
    input.addEventListener("change", () => { rateChosen = hz; rateFormState(); });
    const text = document.createElement("span");
    text.textContent = `${hz} Hz`;
    const est = document.createElement("span");
    est.className = "est";
    est.dataset.hz = String(hz);
    label.append(input, text, est);
    box.append(label);
  }
}

function rateFormState() {
  $("ratesave").disabled = rateBusy || rateChosen == null || rateChosen === rateSaved;
  for (const input of $("raterates").querySelectorAll("input")) input.checked = Number(input.value) === rateChosen;
}

function showRate(st) {
  drawRates();
  $("ratecard").hidden = false;
  if (st.sampling && rateSaved == null) { rateSaved = rateChosen = st.sampling.rate_hz; }     // first look: show what is saved; later looks leave the form alone
  for (const el of $("raterates").querySelectorAll(".est")) {
    const r = ((st.capacity || {}).rates || []).find((x) => String(x.hz) === el.dataset.hz);
    el.textContent = r && r.seconds > 0 ? `(about ${fmtDuration(r.seconds)} of space)` : "";
  }
  rateFormState();
}

async function saveRate() {
  const msg = $("ratemsg");
  rateBusy = true;
  msg.className = "";
  msg.textContent = "Saving…";
  $("ratesave").disabled = true;
  try {
    const r = await fetch("/api/sampling", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                              body: JSON.stringify({ rate_hz: rateChosen }) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    rateSaved = rateChosen = body.rate_hz;
    msg.textContent = `Saved: ${rateSaved} Hz.`;
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not saved: ${e.message}`;
  } finally {
    rateBusy = false;
    rateFormState();
  }
}
$("ratesave").addEventListener("click", saveRate);

// ---- sampling at boot --------------------------------------------------------------------------------------------
let bootSaved = null, bootBusy = false;

function bootFormState() {
  const dirty = !bootSaved || $("bootenable").checked !== bootSaved.enabled;
  $("bootsave").disabled = bootBusy || !dirty;
}

function showBoot(st) {
  $("bootcard").hidden = false;
  const a = st.autostart;
  if (!a) return;
  if (!bootSaved) $("bootenable").checked = a.enabled;       // first look: show what is saved; later looks leave the form alone
  bootSaved = { enabled: a.enabled };
  const msg = $("bootmsg");
  if (!bootBusy && !msg.dataset.keep) {
    msg.className = a.state === "failed" ? "bad" : "";
    msg.textContent = a.state === "waiting" ? `Sampling at ${a.rate_hz} Hz starts in ${Math.ceil(a.seconds_left || 0)} s.`
      : a.state === "started" ? `Sampling started automatically after this boot (${a.rate_hz} Hz).`
      : a.state === "failed" ? `Sampling did not start after this boot: ${a.error}`
      : a.enabled ? `On: after a boot, sampling starts at ${a.rate_hz} Hz about ${a.delay_s} s later.` : "Off: the instrument waits after a boot.";
  }
  bootFormState();
}

async function saveBoot() {
  const msg = $("bootmsg");
  bootBusy = true;
  msg.dataset.keep = "1";
  msg.className = "";
  msg.textContent = "Saving…";
  $("bootsave").disabled = true;
  try {
    const r = await fetch("/api/autostart", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" },
                                              body: JSON.stringify({ enabled: $("bootenable").checked }) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    bootSaved = { enabled: body.autostart.enabled };
    msg.textContent = bootSaved.enabled ? `Saved. After a boot, sampling starts at ${body.autostart.rate_hz} Hz about ${body.autostart.delay_s} s later.`
                                         : "Saved. After a boot, the instrument waits.";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not saved: ${e.message}`;
  } finally {
    bootBusy = false;
    setTimeout(() => { delete msg.dataset.keep; }, 6000);
    bootFormState();
  }
}
$("bootenable").addEventListener("change", bootFormState);
$("bootsave").addEventListener("click", saveBoot);

// ---- image information: auxiliary data written into every image's metadata ----------------------------------------------------------
let auxSaved = null, auxBusy = false;

function auxValues() { return { refractive_index: parseFloat($("auxindex").value), path_length_mm: parseFloat($("auxpath").value), station_id: $("auxstation").value, note: $("auxnote2").value }; }
function spineFor(mm) { return ["50", "25", "12.5"].find((v) => +v === mm) || "other"; }
function auxShow(a) {
  $("auxindex").value = a.refractive_index;
  $("auxpath").value = a.path_length_mm;
  $("auxspine").value = spineFor(a.path_length_mm);
  $("auxstation").value = a.station_id;
  $("auxnote2").value = a.note;
}
function auxFormState() {
  const v = auxValues();
  const ok = v.refractive_index >= 1 && v.refractive_index <= 2 && v.path_length_mm >= 1 && v.path_length_mm <= 200;
  $("auxsave").disabled = auxBusy || !auxSaved || !ok || (v.refractive_index === auxSaved.refractive_index && v.path_length_mm === auxSaved.path_length_mm && v.station_id.trim() === auxSaved.station_id && v.note.trim() === auxSaved.note);
}

function showAux(st) {
  $("auxcard").hidden = false;
  const off = st.sampling && st.sampling.aux ? st.sampling.aux.offset_mm : null;
  $("offsetnow").textContent = off != null ? `Measured offset: ${off} mm.` : "The offset has not been measured: images carry none and the Preview page uses its placeholder.";
  if (st.sampling && !auxSaved) {                       // first look: show what is saved; later looks leave the form alone
    auxSaved = st.sampling.aux;
    auxShow(auxSaved);
  }
  auxFormState();
}

async function saveAux() {
  const msg = $("auxmsg");
  auxBusy = true;
  msg.className = "";
  msg.textContent = "Saving…";
  $("auxsave").disabled = true;
  try {
    const r = await fetch("/api/aux", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" }, body: JSON.stringify(auxValues()) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    auxSaved = body.aux;
    auxShow(auxSaved);
    msg.textContent = "Saved. It applies from the next start of sampling.";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not saved: ${e.message}`;
  } finally {
    auxBusy = false;
    auxFormState();
  }
}
for (const id of ["auxindex", "auxpath", "auxstation", "auxnote2"]) $(id).addEventListener("input", auxFormState);
$("auxspine").addEventListener("change", () => {            // a spine fills in its path length; "other" leaves the value to be typed
  if ($("auxspine").value !== "other") $("auxpath").value = $("auxspine").value;
  auxFormState();
});
$("auxpath").addEventListener("input", () => { $("auxspine").value = spineFor(parseFloat($("auxpath").value)); });
$("auxsave").addEventListener("click", saveAux);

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
  if (!(await askConfirm("Change WiFi settings", `Change ${what}? The WiFi restarts and every device is disconnected.`, "Change"))) return;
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
  if (!(await askConfirm("Set the clock", ["Set the instrument's clock to this device's time?", `This device: ${utcText(Date.now() / 1000)}`, `Instrument: ${instrument}`], "Set the clock"))) return;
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

// ---- laser and camera settings: saved on the instrument, used by sampling and the live camera from their next start -----------------
let optSaved = null, optDefaults = null, optBusy = false;

function optValues() { return { laser_duty: parseFloat($("optduty").value), laser_pulse_us: parseFloat($("optpulse").value), gain: parseFloat($("optgain").value) }; }
function optShow(o) { $("optduty").value = o.laser_duty; $("optpulse").value = o.laser_pulse_us; $("optgain").value = o.gain; }
function optFormState() {
  const v = optValues();
  const dirty = !optSaved || Object.keys(optSaved).some((k) => v[k] !== optSaved[k]);
  const ok = Object.values(v).every((x) => !isNaN(x));
  $("optsave").disabled = optBusy || !dirty || !ok;
}
async function loadOptics() {
  try {
    const r = await fetch("/api/optics", { cache: "no-store" });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    optSaved = body.optics;
    optDefaults = body.defaults;
    optShow(optSaved);
    const lim = body.limits;
    $("optduty").max = lim.laser_duty[1];
    $("optpulse").min = lim.laser_pulse_us[0];
    $("optpulse").max = lim.laser_pulse_us[1];
    $("optgain").max = lim.gain[1];
    $("optlimits").textContent = `Limits: the laser current is capped at ${lim.laser_duty[1]} % of the maximum (below the laser module's rating) and the pulse width at ${lim.laser_pulse_us[1]} µs, ` +
      "which keeps the pulse energy low and the blur of a moving particle small.";
    optFormState();
  } catch (e) {
    $("optmsg").className = "bad";
    $("optmsg").textContent = `The settings could not be read: ${e.message}`;
  }
}
async function saveOptics() {
  const msg = $("optmsg");
  optBusy = true;
  msg.className = "";
  msg.textContent = "Saving…";
  $("optsave").disabled = true;
  try {
    const r = await fetch("/api/optics", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" }, body: JSON.stringify(optValues()) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    optSaved = body.optics;
    optShow(optSaved);                                 // the pulse width is shown as the instrument can make it (40 ns steps)
    msg.textContent = "Saved. It applies from the next start of sampling or of the live camera.";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not saved: ${e.message}`;
  } finally {
    optBusy = false;
    optFormState();
  }
}
for (const id of ["optduty", "optpulse", "optgain"]) $(id).addEventListener("input", optFormState);
$("optsave").addEventListener("click", saveOptics);
$("optdefaults").addEventListener("click", () => { if (optDefaults) { optShow(optDefaults); $("optmsg").textContent = ""; optFormState(); } });

// ---- temperature limit while docked: saved on the instrument; the guard (thermal.py) reads it at its next poll ----------------------
let thSaved = null, thDefaults = null, thBusy = false;
const TH_FIELDS = { STOP_C: "thstop", RESUME_C: "thresume", APPLY_BELOW_MV: "thapply", RELEASE_ABOVE_MV: "threlease" };

function thValues() { const o = {}; for (const [k, id] of Object.entries(TH_FIELDS)) o[k] = parseFloat($(id).value); return o; }
function thShow(o) { for (const [k, id] of Object.entries(TH_FIELDS)) $(id).value = o[k]; }
function thFormState() {
  const v = thValues();
  const dirty = !thSaved || Object.keys(thSaved).some((k) => v[k] !== thSaved[k]);
  const ok = Object.values(v).every((x) => !isNaN(x));
  $("thsave").disabled = thBusy || !dirty || !ok;
}
async function loadThermal() {
  try {
    const r = await fetch("/api/thermal", { cache: "no-store" });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    thSaved = body.settings;
    thDefaults = body.defaults;
    thShow(thSaved);
    const lim = body.limits;
    $("thstop").min = lim.STOP_C[0]; $("thstop").max = lim.STOP_C[1];
    $("thresume").min = lim.RESUME_C[0]; $("thresume").max = lim.RESUME_C[1];
    for (const id of ["thapply", "threlease"]) { $(id).min = lim.APPLY_BELOW_MV[0]; $(id).max = lim.APPLY_BELOW_MV[1]; }
    $("thermallimits").textContent = `Limits: stop ${lim.STOP_C[0]} to ${lim.STOP_C[1]} °C, resume ${lim.RESUME_C[0]} to ${lim.RESUME_C[1]} °C (below the stop temperature), ` +
      `voltages ${lim.APPLY_BELOW_MV[0]} to ${lim.APPLY_BELOW_MV[1]} mV (the dropped voltage not below the applying one). The cell's charge limit is 45 °C.`;
    thFormState();
  } catch (e) {
    $("thmsg").className = "bad";
    $("thmsg").textContent = `The settings could not be read: ${e.message}`;
  }
}
async function saveThermal() {
  const msg = $("thmsg");
  thBusy = true;
  msg.className = "";
  msg.textContent = "Saving…";
  $("thsave").disabled = true;
  try {
    const r = await fetch("/api/thermal", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" }, body: JSON.stringify(thValues()) });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    thSaved = body.settings;
    thShow(thSaved);
    msg.textContent = "Saved. It applies within about 10 seconds.";
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Not saved: ${e.message}`;
  } finally {
    thBusy = false;
    thFormState();
  }
}
for (const id of Object.values(TH_FIELDS)) $(id).addEventListener("input", thFormState);
$("thsave").addEventListener("click", saveThermal);
$("thdefaults").addEventListener("click", () => { if (thDefaults) { thShow(thDefaults); $("thmsg").textContent = ""; thFormState(); } });

brand("config");
loadOptics();
loadThermal();
document.addEventListener("visibilitychange", poll);
poll();
setInterval(poll, POLL_MS);
