// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
"use strict";
// Shared by the pages (loaded before each page's own script): element lookup and the branding.

const $ = (id) => document.getElementById(id);

// The brand's logo, title, icon and notice, as the status page has always shown them. `suffix` is added to the tab title.
async function brand(suffix) {
  try {
    const r = await fetch("/api/branding", { cache: "no-store" });
    if (!r.ok) return;
    const b = await r.json();
    document.title = suffix ? `${b.title} ${suffix}` : b.title;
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
    if (b.touch_icon) {  // the icon (and name) a phone's "Add to Home Screen" takes
      const touch = document.createElement("link");
      touch.rel = "apple-touch-icon";
      touch.href = "/apple-touch-icon.png";
      const name = document.createElement("meta");
      name.name = "apple-mobile-web-app-title";
      name.content = b.title;
      document.head.append(touch, name);
    }
    $("notice-text").textContent = b.notice || "";
  } catch (e) { /* the page works without branding */ }
}

function fmtDuration(s) {
  if (s == null) return "unknown";
  s = Math.round(s);
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  return `${m} min ${s % 60} s`;
}

const utcText = (unixSeconds) => new Date(unixSeconds * 1000).toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC");

// the auxiliary data a run's frames carry (refractive index, path length, station ID and note) as one line, or "" when it has none
function auxText(aux) {
  const parts = [];
  if (aux && aux.refractive_index != null) parts.push(`Refractive index: ${aux.refractive_index}`);
  if (aux && aux.path_length_mm != null) parts.push(`Path length: ${aux.path_length_mm} mm`);
  if (aux && aux.offset_mm != null) parts.push(`Offset: ${aux.offset_mm} mm`);
  if (aux && aux.station_id) parts.push(`Station ID: ${aux.station_id}`);
  if (aux && aux.note) parts.push(`Note: ${aux.note}`);
  return parts.join(" · ");
}

function fmtBytes(b) {
  if (b >= 1e9) return `${(b / 1e9).toFixed(1)} GB`;
  if (b >= 1e6) return `${(b / 1e6).toFixed(0)} MB`;
  return `${Math.max(1, Math.round(b / 1e3))} kB`;
}

// "1 frame", "2 frames"
function framesText(n) { return `${n.toLocaleString()} ${n === 1 ? "frame" : "frames"}`; }

// A confirmation in the style of the Preview page's Laser active dialog (the styling is in style.css), instead of the browser's own box: a title,
// one or more paragraphs and an OK and a Cancel button. Resolves to true only on the OK button; Cancel and Esc give false.
function askConfirm(title, paragraphs, okLabel) {
  const d = document.createElement("dialog");
  const h = document.createElement("h2");
  h.textContent = title;
  d.append(h);
  for (const text of [].concat(paragraphs)) {
    const p = document.createElement("p");
    p.textContent = text;
    d.append(p);
  }
  const row = document.createElement("div");
  row.className = "row";
  const ok = document.createElement("button"), cancel = document.createElement("button");
  ok.type = cancel.type = "button";
  ok.textContent = okLabel || "OK";
  cancel.textContent = "Cancel";
  row.append(ok, cancel);
  d.append(row);
  document.body.append(d);
  return new Promise((resolve) => {
    let done = false;
    const finish = (answer) => {          // not left to the dialog's close event: the answer and the removal happen here
      if (done) return;
      done = true;
      if (d.open) d.close();
      d.remove();
      resolve(answer);
    };
    ok.onclick = () => finish(true);
    cancel.onclick = () => finish(false);
    d.addEventListener("cancel", (e) => { e.preventDefault(); finish(false); });      // Esc
    d.showModal();
    cancel.focus();                       // Enter does not confirm by accident
  });
}
