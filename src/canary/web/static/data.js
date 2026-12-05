// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The data page: deleting the stored data between two dates, and the recorded runs with their downloads and deletion. common.js (loaded first) has $ and brand().

const ZIP_MB_KEY = "canary.data.zip_mb";
const ZIP_MB_DEFAULT = 2000, ZIP_MB_MIN = 10, ZIP_MB_MAX = 100000;
let lastRuns = null;

// the size a download zip is limited to (MB, kept on this device); a run larger than it is offered in parts of about that size
function zipMb() {
  try {
    const v = parseFloat(localStorage.getItem(ZIP_MB_KEY));
    if (v >= ZIP_MB_MIN && v <= ZIP_MB_MAX) return v;
  } catch (e) { /* the default */ }
  return ZIP_MB_DEFAULT;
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
  const frameBytes = Math.max(1, run.bytes / run.frames);               // the run's average, the events log included
  const partFrames = Math.max(1, Math.floor(zipMb() * 1e6 / frameBytes));
  if (run.frames <= partFrames) {
    wrap.append(link("Download zip", base));
    return wrap;
  }
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = `Download in ${Math.ceil(run.frames / partFrames)} parts`;
  const list = document.createElement("div");
  for (let start = 0; start < run.frames; start += partFrames) {
    const end = Math.min(start + partFrames, run.frames) - 1;
    list.append(link(`Frames ${start}\u2013${end} (${fmtBytes((end - start + 1) * frameBytes)})`, `${base}?from=${start}&to=${end}`));
  }
  details.append(summary, list);
  wrap.append(details);
  return wrap;
}

function showRuns(d) {
  lastRuns = d;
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
    meta.textContent = `${framesText(run.frames)}, ${fmtBytes(run.bytes)}`;
    row.append(head, meta);
    const aux = auxText(run.aux);
    if (aux) {
      const info = document.createElement("div");
      info.className = "runmeta";
      info.textContent = aux;
      row.append(info);
    }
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
  if (!(await askConfirm("Delete run", [`${runLabel(run.name)}: ${framesText(run.frames)}, ${fmtBytes(run.bytes)}.`,
      "This removes its frames and events log from the instrument and cannot be undone. Download it first if you need it."], "Delete"))) return;
  msg.hidden = false;
  msg.textContent = "Deleting…";
  try {
    const r = await fetch(`/api/runs/${encodeURIComponent(run.name)}`, { method: "DELETE", headers: { "X-CANARY": "1" } });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    msg.textContent = `Deleted ${runLabel(run.name)} (${framesText(body.deleted.frames)}, ${fmtBytes(body.deleted.bytes)}).`;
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

// ---- delete the stored data between two dates: the runs that started from the first date to the end of the second ----------------------------
// (the dates come from /api/runs/dates; loadRuns, above, shows the list)
let delCount = null;

async function delCall(from, to, dryRun) {
  const r = await fetch("/api/runs/delete-between", { method: "POST", headers: { "X-CANARY": "1", "Content-Type": "application/json" }, body: JSON.stringify({ from, to, dry_run: dryRun }) });
  const body = await r.json();
  if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
  return body;
}
function delText(c) { return `${c.runs === 1 ? "1 run" : `${c.runs} runs`}, ${framesText(c.frames)}, ${fmtBytes(c.bytes)}`; }
function delFill(sel, dates, keep) {
  const ph = document.createElement("option");
  ph.value = "";
  ph.textContent = dates.length ? "Choose a date…" : "No data stored";
  sel.replaceChildren(ph, ...dates.map((d) => { const o = document.createElement("option"); o.value = d.date; o.textContent = `${d.date} (${d.runs === 1 ? "1 run" : `${d.runs} runs`})`; return o; }));
  sel.value = dates.some((d) => d.date === keep) ? keep : "";
}
async function delLoadDates() {
  try {
    const r = await fetch("/api/runs/dates", { cache: "no-store" });
    const body = await r.json();
    if (!r.ok || !body.ok) throw new Error(body.error || `status ${r.status}`);
    delFill($("delfrom"), body.dates, $("delfrom").value);
    delFill($("delto"), body.dates, $("delto").value);
  } catch (e) {
    $("delcount").className = "bad";
    $("delcount").textContent = `Could not read the dates: ${e.message}`;
  }
}
async function delPreview(keepMsg) {
  const from = $("delfrom").value, to = $("delto").value;
  delCount = null;
  $("delgo").disabled = true;
  if (!keepMsg) $("delmsg").textContent = "";
  $("delcount").className = "";
  if (!from || !to) { $("delcount").textContent = ""; return; }
  if (to < from) { $("delcount").className = "bad"; $("delcount").textContent = "The end date is before the start date."; return; }
  try {
    const c = await delCall(from, to, true);
    if ($("delfrom").value !== from || $("delto").value !== to) return;           // a date changed meanwhile
    delCount = c;
    $("delcount").textContent = c.runs ? `${delText(c)} started from ${from} to ${to} (UTC).` : `No runs started from ${from} to ${to} (UTC).`;
    $("delgo").disabled = !c.runs;
  } catch (e) {
    $("delcount").className = "bad";
    $("delcount").textContent = `Could not count the runs: ${e.message}`;
  }
}
async function delRun() {
  const from = $("delfrom").value, to = $("delto").value, msg = $("delmsg");
  if (!from || !to || !delCount || !delCount.runs) return;
  if (!(await askConfirm("Delete stored data", [`${delText(delCount)} that started from ${from} to ${to} (UTC, both days included).`,
      "This removes their images and logs from the instrument and cannot be undone. Download them first if you need them."], "Delete"))) return;
  $("delgo").disabled = true;
  msg.className = "";
  msg.textContent = "Deleting…";
  try {
    const c = await delCall(from, to, false);
    msg.textContent = `Deleted ${delText(c)}.` + (c.left.length ? ` Left alone: ${c.left.join("; ")}` : "");
  } catch (e) {
    msg.className = "bad";
    msg.textContent = `Could not delete: ${e.message}`;
  }
  await delLoadDates();
  loadRuns();                                                      // the list below
  delPreview(true);                                                // the count after the deletion; the message above stays
}
$("delfrom").addEventListener("change", () => delPreview(false));
$("delto").addEventListener("change", () => delPreview(false));
$("delgo").addEventListener("click", delRun);
delLoadDates();

$("zipmb").value = zipMb();
$("zipmb").addEventListener("change", () => {
  const v = parseFloat($("zipmb").value);
  const mb = isNaN(v) ? zipMb() : Math.round(Math.min(ZIP_MB_MAX, Math.max(ZIP_MB_MIN, v)));
  $("zipmb").value = mb;
  try { localStorage.setItem(ZIP_MB_KEY, String(mb)); } catch (e) { /* not kept */ }
  if (lastRuns) showRuns(lastRuns);
});

brand("data");
document.addEventListener("visibilitychange", loadRuns);
loadRuns();
setInterval(loadRuns, 15000);
