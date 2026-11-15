// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// The data page: the recorded runs, their downloads and deletion. common.js (loaded first) has $ and brand().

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

brand("data");
document.addEventListener("visibilitychange", loadRuns);
loadRuns();
setInterval(loadRuns, 15000);
