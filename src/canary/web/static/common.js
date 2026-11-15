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

// the auxiliary data a run's frames carry (station ID and note) as one line, or "" when neither was set
function auxText(aux) {
  const parts = [];
  if (aux && aux.station_id) parts.push(`Station ID: ${aux.station_id}`);
  if (aux && aux.note) parts.push(`Note: ${aux.note}`);
  return parts.join(" · ");
}
