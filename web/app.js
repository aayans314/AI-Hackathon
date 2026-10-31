"use strict";
/* Sajag frontend: landing, official view, resident view. Vanilla JS, no external requests. */
const $ = (q, el = document) => el.querySelector(q);
const $$ = (q, el = document) => [...el.querySelectorAll(q)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtMin = (m) => { m = Math.max(0, Math.round(m)); const h = Math.floor(m / 60), r = m % 60; return h ? `${h} h ${String(r).padStart(2, "0")} min` : `${r} min`; };
const NE = { "Rasuwagadhi (border)": "रसुवागढी", Timure: "टिमुरे", Syaphrubesi: "स्याफ्रुबेसी", Betrawati: "बेत्रावती",
  "Trishuli Bazar": "त्रिशूली बजार", Galchhi: "गल्छी", Malekhu: "मलेखु", Muglin: "मुग्लिन", Devghat: "देवघाट" };
const NEED = { rescue: "Rescue", medical: "Medicine", food_water: "Food and water", shelter: "Shelter",
  infrastructure: "Road or bridge", hazard_warning: "Danger reported", other: "Other" };
const SEV = { evacuate: ["Evacuate", "bad"], warning: ["Warning", "warn"], watch: ["Watch", "warn"], advisory: ["Advisory", ""] };
const BT = "bhotekoshi_trishuli";   // the river with the simulation, arrival times and map
const LAKE_NAMES = { imja: ["Imja Tsho", "Everest region"], tsho_rolpa: ["Tsho Rolpa", "Rolwaling valley"] };
const ICON = {
  home: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>`,
  shield: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/></svg>`,
  info: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>`,
};

const S = {
  role: localStorage.getItem("sajag-role"), token: localStorage.getItem("sajag-token"),
  name: localStorage.getItem("sajag-name") || "", area: localStorage.getItem("sajag-area") || "Betrawati",
  tab: "rivers", river: "bhotekoshi_trishuli", admin: null, pub: null, alert: null, editing: false,
  simSpeed: "2", useClaude: true, alertSource: "surge", station: null, timer: null,
};
const cache = {};
function put(id, html) {
  const el = document.getElementById(id);
  if (!el || cache[id] === html) return;
  cache[id] = html;
  el.innerHTML = html;
}
function toast(msg, err = false) {
  $$(".toast").forEach((x) => x.remove());
  const t = document.createElement("div");
  t.className = "toast" + (err ? " err" : "");
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), err ? 5000 : 2600);
}
async function api(path, body) {
  const opt = { headers: { "Content-Type": "application/json" } };
  if (S.token) opt.headers["X-Sajag-Token"] = S.token;
  if (body !== undefined) { opt.method = "POST"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  let j = {};
  try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (r.status === 401 && path !== "/api/login") { logout(); throw new Error(j.error || "Please log in again."); }
  if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
  return j;
}
async function busy(btn, label, work) {
  const old = btn ? btn.textContent : "";
  if (btn) { btn.disabled = true; btn.textContent = label; }
  try { return await work(); } catch (e) { toast(e.message, true); } finally { if (btn) { btn.disabled = false; btn.textContent = old; } }
}
function setRole(role, token, name) {
  S.role = role; S.token = token || null; S.name = name || "";
  role ? localStorage.setItem("sajag-role", role) : localStorage.removeItem("sajag-role");
  token ? localStorage.setItem("sajag-token", token) : localStorage.removeItem("sajag-token");
  localStorage.setItem("sajag-name", S.name);
}
function logout() {
  if (S.token) fetch("/api/logout", { method: "POST", headers: { "X-Sajag-Token": S.token } }).catch(() => {});
  setRole(null);
  S.admin = S.pub = S.alert = null;
  route();
}

/* ---------- shared pieces ---------- */
function riverChips(rivers, current) {
  const tip = { normal: "Normal", watch: "Flood watch", danger: "Danger", nodata: "No data yet" };
  return `<div class="rivers">${rivers.map((r) => `<button class="rchip ${r.id === current ? "on" : ""}" data-act="river" data-id="${esc(r.id)}"
      ${r.active ? `title="${esc(tip[r.status] || "")}"` : "disabled title='No data yet'"}><i class="dot s-${esc(r.status || "nodata")}"></i>${esc(r.name)}<span>${esc(r.ne)}</span></button>`).join("")}</div>`;
}
function lineChart(points, key, ref, opt = {}) {
  if (!points.length) return "";
  const W = 1000, H = 140, P = 6, vals = points.map((p) => p[key]);
  const max = Math.max(ref * 1.15, ...vals), min = opt.min ?? 0;
  const n = opt.slots || points.length;
  const x = (i) => P + ((W - 2 * P) * i) / Math.max(n - 1, 1);
  const y = (v) => H - P - ((H - 2 * P) * (v - min)) / Math.max(max - min, 1e-9);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
  const area = `${line}L${x(points.length - 1).toFixed(1)},${H - P}L${x(0).toFixed(1)},${H - P}Z`;
  const ry = y(ref).toFixed(1);
  const gap = opt.slots && points.length < opt.slots
    ? `<rect x="${x(points.length - 1).toFixed(1)}" y="0" width="${(W - x(points.length - 1)).toFixed(1)}" height="${H}" fill="rgba(255,255,255,.10)"/>` : "";
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(opt.label || "chart")}">
    ${gap}<path d="${area}" fill="rgba(255,255,255,.16)"/>
    <path d="${line}" fill="none" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
    <line x1="0" x2="${W}" y1="${ry}" y2="${ry}" stroke="#fff" stroke-width="1.5" stroke-dasharray="7 6" opacity=".85" vector-effect="non-scaling-stroke"/></svg>`;
}
function mapSVG(map, towns, frontKm, me) {
  const lat0 = 28.40, lat1 = 27.64, lon0 = 84.28, lon1 = 85.56, W = 640;
  const kx = Math.cos((28 * Math.PI) / 180), K = W / ((lon1 - lon0) * kx), H = Math.round((lat0 - lat1) * K);
  const X = (lon) => ((lon - lon0) * kx * K).toFixed(1), Y = (lat) => ((lat0 - lat) * K).toFixed(1);
  const pts = map.towns.slice().sort((a, b) => a.km - b.km);
  const path = pts.map((t, i) => `${i ? "L" : "M"}${X(t.lon)},${Y(t.lat)}`).join("");
  let front = "";
  if (frontKm != null && frontKm > 0) {
    const seg = [];
    for (let i = 0; i < pts.length; i++) {
      if (pts[i].km <= frontKm) { seg.push([pts[i].lon, pts[i].lat]); continue; }
      const a = pts[i - 1], b = pts[i], f = (frontKm - a.km) / Math.max(b.km - a.km, 1e-9);
      seg.push([a.lon + (b.lon - a.lon) * f, a.lat + (b.lat - a.lat) * f]);
      break;
    }
    front = `<path d="${seg.map((p, i) => `${i ? "L" : "M"}${X(p[0])},${Y(p[1])}`).join("")}" fill="none" stroke="#c0392b" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" opacity=".9"/>`;
  }
  const st = Object.fromEntries((towns || []).map((t) => [t.place, t.status]));
  const color = (p) => ({ hit: "#c0392b", soon: "#e08a00", later: "#e9b949" }[st[p]] || "#13708f");
  const LBL = { "Rasuwagadhi (border)": [-12, -6, "end", "Rasuwagadhi"], Timure: [-12, 13, "end"], Syaphrubesi: [-12, 5, "end"],
    Betrawati: [12, 0, "start"], "Trishuli Bazar": [12, 14, "start"], Galchhi: [10, 20, "start"], Malekhu: [-10, -12, "end"],
    Muglin: [0, -16, "middle"], Devghat: [12, 18, "start"] };
  const dots = pts.map((t) => {
    const [dx, dy, anchor, label] = LBL[t.place] || [10, 4, "start"];
    const mine = t.place === me;
    return `<g>${mine ? `<circle cx="${X(t.lon)}" cy="${Y(t.lat)}" r="13" fill="none" stroke="#142330" stroke-width="2.5"/>` : ""}
      <circle cx="${X(t.lon)}" cy="${Y(t.lat)}" r="7" fill="${color(t.place)}" stroke="#fff" stroke-width="2"/>
      <text x="${(+X(t.lon) + dx).toFixed(1)}" y="${(+Y(t.lat) + dy).toFixed(1)}" text-anchor="${anchor}" font-size="${mine ? 15 : 13}"
        font-weight="${mine ? 700 : 600}" fill="#142330" paint-order="stroke" stroke="#fff" stroke-width="4">${esc(label || t.place)}</text></g>`;
  }).join("");
  const by = Y(28.3);
  const ktm = map.kathmandu;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of the Bhotekoshi-Trishuli river and towns">
    <rect width="${W}" height="${H}" fill="#f6f9fa" rx="12"/>
    <line x1="0" x2="${W}" y1="${by}" y2="${by}" stroke="#9aa9b3" stroke-dasharray="6 6"/>
    <text x="16" y="${(+by - 10).toFixed(0)}" font-size="12" fill="#5a6a76">China (Tibet)</text>
    <text x="16" y="${(+by + 20).toFixed(0)}" font-size="12" fill="#5a6a76">Nepal</text>
    <path d="${path}" fill="none" stroke="#9cc8d8" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
    ${front}${dots}
    <rect x="${(+X(ktm.lon) - 6).toFixed(1)}" y="${(+Y(ktm.lat) - 6).toFixed(1)}" width="12" height="12" fill="#5a6a76" rx="2"/>
    <text x="${(+X(ktm.lon) - 12).toFixed(1)}" y="${(+Y(ktm.lat) + 5).toFixed(1)}" font-size="13" fill="#5a6a76" text-anchor="end">Kathmandu</text>
    <text x="${W - 24}" y="${H - 50}" font-size="14" font-weight="700" fill="#5a6a76" text-anchor="middle">N</text>
    <path d="M${W - 24} ${H - 44} l0 24 M${W - 30} ${H - 36} l6 -8 l6 8" stroke="#5a6a76" stroke-width="2" fill="none"/></svg>`;
}

// Approximate outline of Nepal (lon, lat) traced through border towns; good enough for an overview map.
const NEPAL = [[80.06, 28.84], [80.25, 29.45], [80.55, 29.85], [80.9, 30.2], [81.3, 30.45], [81.9, 30.2], [82.5, 29.95], [83.0, 29.7],
  [83.95, 29.33], [84.5, 28.85], [85.1, 28.5], [85.38, 28.28], [85.96, 27.97], [86.3, 28.05], [86.93, 27.99], [87.6, 27.85], [88.15, 27.8],
  [88.2, 27.3], [88.05, 26.85], [88.16, 26.65], [88.08, 26.36], [87.27, 26.38], [86.6, 26.45], [85.9, 26.62], [85.3, 26.75], [84.87, 27.0],
  [84.1, 27.38], [83.45, 27.47], [82.75, 27.5], [81.63, 28.02], [81.0, 28.4], [80.6, 28.65], [80.2, 28.72]];
const CITIES = [["Kathmandu", 85.324, 27.717, 10, 4, "start"], ["Pokhara", 83.985, 28.209, -9, 4, "end"],
  ["Biratnagar", 87.272, 26.455, 9, 4, "start"], ["Nepalgunj", 81.617, 28.05, 9, 13, "start"]];
const STN_LBL = { bhotekoshi_trishuli: [11, -9, "start"], bagmati: [-11, 15, "end"], narayani: [-11, 5, "end"],
  koshi: [-11, 5, "end"], karnali: [11, 5, "start"] };
// Real border + rivers come from web/map_data.json (python get_map.py). Without it: approximate outline and courses.
let MAPDATA = null;
function loadMapData() {
  fetch("/map_data.json").then((r) => (r.ok ? r.json() : null)).then((d) => {
    if (!d || !d.border || !d.border.length) return;
    MAPDATA = d;
    ["rv-nepal", "r-map", "r-nepal"].forEach((k) => delete cache[k]);
    if (S.role === "official" && S.admin) renderRivers(S.admin, S.admin.sim || {});
    if (S.role === "resident" && S.pub) renderResident();
  }).catch(() => {});
}
const RIVER_MATCH = { bhotekoshi_trishuli: /trishuli|trisuli/i, bagmati: /bagmati/i, narayani: /narayani|gandak/i,
  koshi: /kosi|koshi|arun|tamur/i, karnali: /karnali|ghaghara|humla/i };
// Approximate courses through towns and confluences on each river (used only without downloaded river data).
const RIVER_FALLBACK = {
  karnali: [[[81.336, 30.157], [81.826, 29.968], [81.61, 29.15], [81.291, 28.644], [81.12, 28.35]]],
  koshi: [[[85.962, 27.965], [85.705, 27.637], [86.3, 27.25], [86.62, 27.08], [87.155, 26.917], [87.16, 26.86], [86.925, 26.525], [86.92, 26.4]],
    [[87.42, 27.87], [87.21, 27.31], [87.155, 26.917]]],
  narayani: [[[83.73, 28.78], [83.6, 28.5], [83.57, 28.35], [83.6, 28.1], [83.45, 27.95], [83.85, 27.88], [84.2, 27.8], [84.43, 27.74],
    [84.42, 27.6], [84.2, 27.5], [83.92, 27.43]]],
  bagmati: [[[85.42, 27.77], [85.35, 27.71], [85.29, 27.66], [85.24, 27.61], [85.35, 27.35], [85.48, 27.07], [85.4, 26.9], [85.28, 26.75]]],
};
function mapNepalSVG(rivers, selected, corridor) {
  const lon0 = 79.8, lon1 = 88.5, lat0 = 30.7, lat1 = 26.1, W = 640;
  const kx = Math.cos((28.4 * Math.PI) / 180), K = W / ((lon1 - lon0) * kx), H = Math.round((lat0 - lat1) * K);
  const X = (lon) => ((lon - lon0) * kx * K).toFixed(1), Y = (lat) => ((lat0 - lat) * K).toFixed(1);
  const line = (pts) => pts.map(([lo, la], i) => `${i ? "L" : "M"}${X(lo)},${Y(la)}`).join("");
  const borderRings = MAPDATA ? MAPDATA.border : [NEPAL];
  const outline = borderRings.map((r) => line(r) + "Z").join("");
  const network = MAPDATA ? MAPDATA.rivers.map((r) => `<path d="${line(r.coords)}"/>`).join("") : "";
  let hl = [];
  if (selected === BT && corridor && corridor.towns) hl = [corridor.towns.slice().sort((a, b) => a.km - b.km).map((t) => [t.lon, t.lat])];
  else if (MAPDATA && RIVER_MATCH[selected]) hl = MAPDATA.rivers.filter((r) => RIVER_MATCH[selected].test(r.name || "")).map((r) => r.coords);
  if (!hl.length && RIVER_FALLBACK[selected]) hl = RIVER_FALLBACK[selected];
  const highlight = hl.map((pts) => `<path d="${line(pts)}"/>`).join("");
  const col = { normal: "#2b7a51", watch: "#e08a00", danger: "#c0392b" };
  const cities = CITIES.map(([n, lo, la, dx, dy, an]) => `<rect x="${(+X(lo) - 4).toFixed(1)}" y="${(+Y(la) - 4).toFixed(1)}" width="8" height="8" rx="1.5" fill="#8a99a4"/>
    <text x="${(+X(lo) + dx).toFixed(1)}" y="${(+Y(la) + dy).toFixed(1)}" text-anchor="${an}" font-size="11.5" fill="#5a6a76" paint-order="stroke" stroke="#f6f9fa" stroke-width="3">${esc(n)}</text>`).join("");
  const stations = rivers.filter((r) => r.lat != null).map((r) => {
    const [dx, dy, an] = STN_LBL[r.id] || [11, 5, "start"];
    const on = r.id === selected, c = r.active ? col[r.status] || "#13708f" : "#fff";
    return `<g>${on ? `<circle cx="${X(r.lon)}" cy="${Y(r.lat)}" r="13" fill="none" stroke="#142330" stroke-width="2.5"/>` : ""}
      <circle cx="${X(r.lon)}" cy="${Y(r.lat)}" r="${on ? 8 : 6}" fill="${c}" stroke="${r.active ? "#fff" : "#9aa9b3"}" stroke-width="2"/>
      <text x="${(+X(r.lon) + dx).toFixed(1)}" y="${(+Y(r.lat) + dy).toFixed(1)}" text-anchor="${an}" font-size="${on ? 14 : 12.5}"
        font-weight="${on ? 700 : 600}" fill="${r.active ? "#142330" : "#9aa9b3"}" paint-order="stroke" stroke="#fff" stroke-width="4">${esc(r.name)}</text></g>`;
  }).join("");
  const src = MAPDATA ? `Border: ${esc(MAPDATA.sources.border)}. Rivers: ${esc(MAPDATA.sources.rivers)}.` : "Approximate outline and river courses.";
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of Nepal with rivers and river stations">
    <rect width="${W}" height="${H}" fill="#f6f9fa" rx="12"/>
    <path d="${outline}" fill="#e6eef2" stroke="#8a99a4" stroke-width="1.5" stroke-linejoin="round"/>
    <g fill="none" stroke="#9cc8d8" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">${network}</g>
    <g fill="none" stroke="#13708f" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" opacity=".9">${highlight}</g>
    <text x="${X(82.6)}" y="${Y(30.5)}" font-size="12" fill="#5a6a76">China (Tibet)</text>
    <text x="${X(84.6)}" y="${Y(26.3)}" font-size="12" fill="#5a6a76">India</text>
    ${cities}${stations}</svg>
    <div class="legend"><span><i style="background:#2b7a51"></i>normal</span><span><i style="background:#e08a00"></i>flood watch</span>
      <span><i style="background:#c0392b"></i>danger</span><span><i style="background:#fff;border:1.5px solid #9aa9b3"></i>no data yet</span>
      <span><i style="background:#13708f;border-radius:2px;width:16px;height:4px"></i>selected river</span></div>
    <p class="note" style="margin-top:4px">${src}</p>`;
}
function peaksCard(f) {
  if (!f || !f.peaks || !f.peaks.length) return `<div class="empty">No history yet.</div>`;
  const dl = f.prediction ? f.prediction.danger_level_m3s : null, max = Math.max(...f.peaks.map((p) => p.q), dl || 0);
  return `<div class="arrivals">${f.peaks.map((p) => `<div class="name">${esc(p.date)}</div>
      <div class="track"><div class="fill ${dl && p.q >= dl ? "hit" : ""}" style="width:${(100 * p.q / max).toFixed(1)}%"></div></div>
      <div class="t">${p.q.toLocaleString("en-US")}<small>m³/s${dl && p.q >= dl ? ", above danger" : ""}</small></div>`).join("")}</div>
    <p class="note">Biggest flow in each year, top 5 since ${f.years ? f.years[0] : 1990}. Modelled flow (GloFAS). Red = above the danger level.</p>`;
}

/* ---------- landing ---------- */
async function renderLanding() {
  clearTimeout(S.timer);
  document.body.className = "";
  let places = Object.keys(NE);
  try { const p = await api("/api/public/state"); places = p.map.towns.map((t) => t.place); } catch (e) { /* offline */ }
  $("#app").innerHTML = `<div class="landing"><div class="landing-inner">
    <div class="wordmark">Sajag<small>सजग</small></div>
    <p class="lead">Flood alerts for the Bhotekoshi–Trishuli river.</p>
    <div class="choices">
      <div class="choice"><div class="icon">${ICON.home}</div><h2>I live along the river</h2><p>See warnings for your area.</p>
        <div class="row"><select id="l-area" aria-label="Your area">${places.map((p) => `<option ${p === S.area ? "selected" : ""}>${esc(p)}</option>`).join("")}</select>
        <button class="btn big" data-act="as-resident">Continue</button></div></div>
      <div class="choice"><div class="icon">${ICON.shield}</div><h2>I'm an official</h2><p>Watch the rivers and send alerts.</p>
        <form id="login"><input id="l-name" placeholder="Your name" autocomplete="name" value="${esc(S.name)}">
          <input id="l-pass" type="password" placeholder="Passcode" autocomplete="current-password">
          <button class="btn big" type="submit">Log in</button>
          <span class="hint">The passcode is shown in the server window.</span></form></div>
    </div></div></div>`;
  $("#login").onsubmit = (e) => {
    e.preventDefault();
    busy(e.submitter, "Logging in...", async () => {
      const j = await api("/api/login", { name: $("#l-name").value.trim(), passcode: $("#l-pass").value });
      setRole("official", j.token, j.name); route();
    });
  };
}

/* ---------- official view ---------- */
function renderAdminShell() {
  document.body.className = "admin";
  $("#app").innerHTML = `<header class="top"><div class="brand">Sajag<small>सजग</small></div>
    <nav class="tabs" role="tablist">${[["rivers", "Rivers"], ["satellite", "Satellite"], ["social", "Social media"], ["alerts", "Alerts"]]
      .map(([k, v]) => `<button role="tab" data-act="tab" data-tab="${k}" aria-selected="${S.tab === k}">${v}</button>`).join("")}</nav>
    <div class="right"><div id="simbar"></div><div class="meta" id="meta"></div><span class="user">${esc(S.name)}</span>
      <button class="linklike" data-act="logout">Log out</button></div></header>
    <main>
      <section id="v-rivers"><h2 class="section-title">River watch</h2><div id="rv-chips"></div><div id="rv-band"></div>
        <div id="rv-bt"><div class="grid"><div class="card"><h3 id="rv-arr-title">Flood arrival times</h3><div id="rv-arr"></div></div>
          <div class="card map"><h3>Along the river</h3><div id="rv-map"></div></div></div>
        <div id="rv-events"></div></div>
        <div id="rv-other"><div class="grid"><div class="card"><h3>Biggest past floods</h3><div id="rv-peaks"></div></div>
          <div class="card map"><h3>Map of Nepal</h3><div id="rv-nepal"></div></div></div></div></section>
      <section id="v-satellite" hidden><h2 class="section-title">Satellite: glacial lakes</h2><div id="sat"></div></section>
      <section id="v-social" hidden><h2 class="section-title">Social media reports</h2>
        <div class="banner">${ICON.info}<div><b>Simulated posts.</b> Once live, these come from public posts on Facebook, Instagram, X and TikTok. Private chats are never read.
          Claude reads each post and sorts it into the list.</div></div>
        <div id="so-controls"></div><div class="grid social-grid"><div id="so-feed"></div><div id="so-cards"></div></div></section>
      <section id="v-alerts" hidden><h2 class="section-title">Public alert</h2>
        <p class="section-sub">Alerts use river sensors only. Social media posts go to the rescue list.</p>
        <div id="al-controls"></div><div class="grid wide-left"><div id="al-draft"></div><div><div id="al-sent"></div><div id="al-log"></div></div></div></section>
    </main>`;
  Object.keys(cache).forEach((k) => delete cache[k]);
  showTab(S.tab);
  renderAlertDraft();
}
function showTab(t) {
  S.tab = t;
  $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === t)));
  ["rivers", "satellite", "social", "alerts"].forEach((k) => { const v = $("#v-" + k); if (v) v.hidden = k !== t; });
}

function renderAdmin() {
  const d = S.admin, sim = d.sim || {};
  put("simbar", sim.running
    ? `<div class="simbar on"><span>Simulation</span><span class="clock">${esc(sim.clock)}</span><button class="btn bad" data-act="sim-reset">Reset</button></div>`
    : `<div class="simbar"><span>Simulation</span><select id="sim-speed" aria-label="Speed">
        ${[["1", "Fast"], ["2", "Normal"], ["4", "Slow"]].map(([v, l]) => `<option value="${v}" ${S.simSpeed === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <button class="btn alarm" data-act="sim-start">Start flood</button></div>`);
  put("meta", `Claude $${d.spend.toFixed(3)} of $${d.cap.toFixed(2)}<br>build ${esc(d.build.slice(11))}`);
  renderRivers(d, sim);
  renderSatellite(d);
  renderSocial(d, sim);
  renderAlertSide(d);
}

function renderRivers(d, sim) {
  if (!d.rivers.some((r) => r.id === S.river && r.active)) S.river = BT;
  put("rv-chips", riverChips(d.rivers, S.river));
  const bt = S.river === BT;
  $("#rv-bt").hidden = !bt;
  $("#rv-other").hidden = false;
  // Same layout for every river (past floods + map under the band); during a flood the flood sections come first.
  const sec = $("#v-rivers"), btEl = $("#rv-bt"), other = $("#rv-other"), floodFirst = bt && sim.running;
  if (floodFirst && btEl.nextElementSibling !== other) sec.insertBefore(btEl, other);
  if (!floodFirst && other.nextElementSibling !== btEl) sec.insertBefore(other, btEl);
  const fc = (d.forecasts || {})[S.river] || (bt ? d.forecast : null);
  let band;
  if (bt && sim.running) {
    const last = sim.gauge[sim.gauge.length - 1] || { level: 0 };
    const next = (sim.towns || []).find((t) => t.status !== "hit");
    const slots = 12;
    band = sim.detected
      ? `<div class="band danger"><div class="band-row"><div><div class="status">Surge detected</div>
          <div class="where">Rasuwagadhi river gauge, 08:40</div></div>
          <div class="stats"><div class="stat"><b>${last.level.toFixed(1)} m</b><span>last reading</span></div>
            <div class="stat"><b>${sim.gauge_silent ? "No signal" : "Live"}</b><span>gauge</span></div>
            ${next ? `<div class="stat"><b>${fmtMin(next.minutes_left)}</b><span>until ${esc(next.place)}</span></div>` : ""}</div></div>
          <div class="chart">${lineChart(sim.gauge, "level", 3.0, { slots, label: "River level at Rasuwagadhi" })}</div>
          <div class="axis"><span>08:30</span><span>dashed: warning level 3 m</span><span>08:41</span></div></div>`
      : `<div class="band"><div class="band-row"><div><div class="status">Normal</div><div class="where">Rasuwagadhi river gauge, live</div></div>
          <div class="stats"><div class="stat"><b>${last.level.toFixed(1)} m</b><span>river level</span></div></div></div>
          <div class="chart">${lineChart(sim.gauge, "level", 3.0, { slots, label: "River level at Rasuwagadhi" })}</div>
          <div class="axis"><span>08:30</span><span>dashed: warning level 3 m</span><span>08:41</span></div></div>`;
  } else if (fc && fc.prediction) {
    const f = fc, p = f.prediction;
    const cls = { NORMAL: "", WARN: "watch", ABOVE_DANGER_NOW: "danger" }[p.status] ?? "";
    const word = { NORMAL: "Normal", WARN: "Flood watch", ABOVE_DANGER_NOW: "Above danger level" }[p.status] ?? p.status;
    band = `<div class="band ${cls}"><div class="band-row"><div><div class="status">${esc(word)}</div>
        <div class="where">${esc(f.name)}, ${esc(p.date)}</div></div>
        <div class="stats"><div class="stat"><b>${p.probability == null ? "n/a" : Math.round(p.probability * 100) + "%"}</b><span>flood chance, 3 days</span></div>
          <div class="stat"><b>${Math.round(p.discharge_m3s)}</b><span>m³/s now</span></div>
          <div class="stat"><b>${Math.round(p.danger_level_m3s)}</b><span>m³/s danger level</span></div></div>
        <button class="btn ghost" data-act="refresh" style="align-self:flex-start">Refresh</button></div>
      <div class="chart">${lineChart(f.history || [], "q", p.danger_level_m3s, { label: "River flow, last 120 days" })}</div>
      <div class="axis"><span>${esc((f.history[0] || {}).d || "")}</span><span>dashed: danger level</span><span>${esc((f.history[f.history.length - 1] || {}).d || "")}</span></div>
      ${f.caught ? `<div class="chipline"><span class="chip">Forecast caught ${f.caught} of ${f.of} past floods</span></div>` : ""}</div>`;
  } else {
    band = bt ? `<div class="empty">No forecast yet. See “Try it yourself” in the README to download the river data.</div>`
      : `<div class="empty">No forecast for this river yet. Run <code>python add_rivers.py</code></div>`;
  }
  put("rv-band", band);
  put("rv-peaks", peaksCard(fc));
  put("rv-nepal", mapNepalSVG(d.rivers, S.river, d.map));
  if (!bt) return;

  let arr, title;
  if (sim.running && sim.detected) {
    title = "Flood arrival times";
    const up = sim.towns.filter((t) => t.status !== "hit");
    const max = Math.max(1, ...up.map((t) => t.minutes_left));
    arr = `<div class="arrivals">${sim.towns.map((t) => `<div class="name">${esc(short(t.place))}</div>
        <div class="track"><div class="fill ${t.status === "hit" ? "hit" : t.status === "soon" ? "soon" : "later"}" style="width:${t.status === "hit" ? 100 : (100 * t.minutes_left / max).toFixed(1)}%"></div></div>
        <div class="t">${t.status === "hit" ? "reached" : "in " + fmtMin(t.minutes_left)}<small>${t.estimated ? "≈" : ""}${esc(t.eta)}</small></div>`).join("")}</div>
      <p class="note">Speeds from the real 26 Aug 2026 flood. ≈ estimated between towns.</p>`;
  } else if (sim.running) {
    title = "Flood arrival times";
    arr = `<div class="empty">No surge.</div>`;
  } else {
    title = "Flood arrival times (replay of 26 Aug 2026)";
    const rp = d.replay;
    const rows = rp ? rp.rows.filter((r) => r.warning_min > 0) : [];
    const max = Math.max(1, ...rows.map((r) => r.warning_min));
    arr = `<div class="row" style="margin-bottom:14px"><label class="field">Surge seen at<select id="rp-at">${d.places.map((p) =>
        `<option ${rp && rp.detected_at === p ? "selected" : ""}>${esc(p)}</option>`).join("")}</select></label>
        <label class="field">Time<input id="rp-time" value="${esc(rp ? rp.time : "08:40")}" size="6"></label>
        <button class="btn ghost" data-act="replay" style="align-self:flex-end">Show</button></div>
      ${rows.length ? `<div class="arrivals">${rows.map((r) => `<div class="name">${esc(short(r.place))}</div>
        <div class="track"><div class="fill ${r.basis === "estimated" ? "est" : ""}" style="width:${(100 * r.warning_min / max).toFixed(1)}%"></div></div>
        <div class="t">${fmtMin(r.warning_min)}<small>${r.basis === "estimated" ? "≈" : ""}${esc(r.eta)}</small></div>`).join("")}</div>
        <p class="note">Warning time each town had on 26 Aug 2026. Striped = estimated between towns.</p>` : ""}`;
  }
  put("rv-arr-title", title);
  put("rv-arr", arr);
  put("rv-map", mapSVG(d.map, sim.running && sim.detected ? sim.towns : [], sim.running ? sim.front_km : null, null) +
    `<div class="legend"><span><i style="background:#c0392b"></i>flooded</span><span><i style="background:#e08a00"></i>within 1 hour</span>
      <span><i style="background:#e9b949"></i>later</span><span><i style="background:#13708f"></i>no flood</span><span>Approximate positions</span></div>`);
  const ev = sim.running ? sim.events.slice() : [];
  if (d.published && sim.running) ev.push({ t: d.published.sim_clock, what: `Alert sent to residents by ${d.published.by}` });
  put("rv-events", ev.length ? `<div class="card" style="margin-top:20px"><h3>What happened</h3><ul class="timeline">${ev.map((e) =>
    `<li><b>${esc(e.t)}</b><span>${esc(e.what)}</span></li>`).join("")}</ul></div>` : "");
}

function renderSatellite(d) {
  if (!d.lakes || !d.lakes.length) {
    put("sat", `<div class="empty">No satellite results yet. Run <code>python ndwi_lakes.py</code></div>`);
    return;
  }
  put("sat", d.lakes.map((L) => {
    const [title, region] = LAKE_NAMES[L.lake] || [L.lake.replace(/_/g, " "), ""];
    const f = L.featured.slice().sort((a, b) => a.date.localeCompare(b.date));
    const first = f[0], last = f[f.length - 1];
    const change = first && last && first !== last ? Math.round((100 * (last.area_km2 - first.area_km2)) / first.area_km2) : null;
    const reviewer = (f.find((x) => x.human) || {}).human;
    const stats = first ? `<div class="lake-stats">
        <div><b>${first.area_km2.toFixed(2)} km²</b><span>${esc(first.date.slice(0, 4))}</span></div>
        <div><b>${last.area_km2.toFixed(2)} km²</b><span>${esc(last.date.slice(0, 4))}</span></div>
        ${change != null ? `<div><b>${change > 0 ? "+" : ""}${change}%</b><span>change</span></div>` : ""}
        <div>${reviewer ? `<span class="chip ok">Checked by ${esc(reviewer.by)}</span>` : `<span class="chip warn">Not checked by a person</span>`}</div></div>` : "";
    const shots = f.filter((x) => x.url).map((x) => `<figure class="shot"><img src="${esc(x.url)}" alt="Satellite image of ${esc(title)}, ${esc(x.date)}, lake edge in yellow">
        <figcaption><b>${esc(x.date.slice(0, 4))}</b><span>${x.area_km2.toFixed(2)} km²</span><span class="note" style="margin:0">${esc(x.image_kind || "")}, ${esc(x.date)}</span></figcaption></figure>`).join("");
    const fallback = !shots && L.combined ? `<figure class="shot"><img src="${esc(L.combined)}" alt="Satellite water map per year" style="aspect-ratio:auto;object-fit:contain;background:#fff"></figure>` : "";
    const others = L.others.filter((x) => x.url);
    return `<div style="margin-bottom:28px"><h3 style="font-size:21px;margin-bottom:2px">${esc(title)}</h3>
        <p class="section-sub">${esc(region)}${region ? ". " : ""}Sentinel-2. Yellow line = lake edge found by the computer.</p>
        ${stats}<div class="shots">${shots || fallback}</div>
        ${others.length ? `<details><summary>Other years (not used)</summary><div class="thumbs">${others.map((x) => `<figure>
          <img src="${esc(x.url)}" alt="${esc(x.date)}"><figcaption>${esc(x.date.slice(0, 4))}: ${esc(
            x.human ? x.human.reason : (x.auto_flags || []).join(", ") || "not used")}</figcaption></figure>`).join("")}</div></details>` : ""}</div>`;
  }).join(""));
}

const short = (p) => String(p).replace(" (border)", "");
const PLATFORM = { facebook: "Facebook", x: "X", tiktok: "TikTok", instagram: "Instagram" };
const prettyMatch = (m) => String(m).replace(/\((\w+)\)/, (_, k) => `(${(NEED[k] || k).toLowerCase()})`);
function needCard(c, sentList) {
  const key = c.posts.join(",");
  const sent = (sentList || []).some((p) => p.join(",") === key);
  const meta = [c.people ? (c.people === 1 ? "1 person" : `${c.people} people`) : "",
    c.households ? (c.households === 1 ? "1 family" : `${c.households} families`) : "",
    ...(c.vulnerable || []).map((v) => v.replace(/_/g, " ")), c.reports > 1 ? `${c.reports} posts` : ""].filter(Boolean).join(", ");
  return `<div class="need u${c.urgency}"><div class="bar"></div>
    <div><h4>${esc(c.place || "Unknown place")}<span>${esc(NEED[c.need] || c.need)}</span></h4><p>${esc(c.summary)}</p><div class="who-meta">${esc(meta)}</div></div>
    <div>${sent ? `<span class="chip ok">Team sent ✓</span>` : `<button class="btn ghost" data-act="dispatch" data-key="${esc(key)}">Mark sent</button>`}</div></div>`;
}
function renderSocial(d, sim) {
  const claude = `<label class="check"><input type="checkbox" data-act="claude-toggle" ${S.useClaude ? "checked" : ""} ${d.has_key ? "" : "disabled"}> Claude reads posts</label>`;
  put("so-controls", sim.running
    ? `<div class="row" style="margin-bottom:14px"><span class="chip">${sim.feed.length} of ${sim.total_posts} posts</span>
        ${sim.parsing ? `<span class="chip warn">Claude is reading new posts…</span>` : ""}${claude}
        ${(sim.notes || []).length ? `<span class="chip bad">${esc(sim.notes[sim.notes.length - 1])}</span>` : ""}</div>`
    : `<div class="row" style="margin-bottom:14px"><button class="btn" data-act="triage">Read example posts</button>${claude}
        <span class="note" style="margin:0">Or start the flood simulation to watch posts arrive.</span></div>`);
  const t = d.triage;
  put("so-cards", t ? `<div class="row" style="margin-bottom:12px"><span class="chip bad">${t.action.length} places need help</span>
      <span class="chip warn">${t.verify.length} to check first</span><span class="chip">${t.missing.length} missing</span></div>
      ${t.action.map((c) => needCard(c, d.dispatched)).join("")}
      <div class="card side" style="margin-top:6px">
        <h4>Check before acting</h4><ul>${t.verify.map((v) => `<li>${esc(v.summary)}</li>`).join("") || "<li>None</li>"}</ul>
        <h4>Missing people</h4><ul>${t.missing.map((m) => `<li>${esc(m.summary)}</li>`).join("") || "<li>None</li>"}</ul>
        <h4>Offers of help</h4><ul>${t.offers.map((o) => `<li>${esc(o.summary)}${o.matches.length ? `<br><span class="note">Best match: ${esc(prettyMatch(o.matches[0]))}</span>` : ""}</li>`).join("") || "<li>None</li>"}</ul>
        <h4>Official updates</h4><ul>${t.official.map((o) => `<li>${esc(o)}</li>`).join("") || "<li>None</li>"}</ul></div>`
    : `<div class="empty">No posts read yet.</div>`);
  put("so-feed", sim.running ? `<div class="card"><h3>Posts coming in</h3><div class="feed">${sim.feed.length ? sim.feed.map((p) => `<div class="post">
        <div class="top-line"><span class="platform p-${esc(p.source)}">${esc(PLATFORM[p.source] || p.source)}</span><span>${esc(p.at)}</span>
          <span class="spacer"></span>${p.read ? `<span class="chip ok">read</span>` : `<span class="chip warn">new</span>`}</div>
        <div class="ne">${esc(p.text)}</div></div>`).join("") : `<div class="empty">Waiting for posts…</div>`}</div></div>` : "");
}

function renderAlertSide(d) {
  const st = Object.entries(d.stations).map(([k, v]) => `<option value="${esc(k)}" ${k === S.station ? "selected" : ""}>${esc(v)}</option>`).join("");
  put("al-controls", `<div class="row" style="margin-bottom:16px"><div class="seg">${[["surge", "Surge"], ["forecast", "River forecast"], ["lake", "Glacial lake"]]
      .map(([k, v]) => `<button data-act="alert-src" data-src="${k}" aria-pressed="${S.alertSource === k}">${v}</button>`).join("")}</div>
      ${S.alertSource === "forecast" ? `<select id="al-station">${st}</select>` : ""}
      <label class="check"><input type="checkbox" data-act="claude-toggle" ${S.useClaude ? "checked" : ""} ${d.has_key ? "" : "disabled"}> Claude writes it</label>
      <button class="btn" data-act="draft">Write draft</button></div>`);
  const p = d.published;
  put("al-sent", p ? `<div class="card sent" style="margin-bottom:16px"><h3>Sent to residents</h3><p class="ne" style="margin:0 0 6px">${esc(p.nepali)}</p>
      <p class="note" style="margin:0">${esc(p.english)}</p><p class="note">Approved by ${esc(p.by)} at ${esc(p.sent_at)}${p.sim_clock ? ` (simulation ${esc(p.sim_clock)})` : ""}.</p></div>` : "");
  const DEC = { approve: ["Approved", "ok"], reject: ["Rejected", "bad"] };
  put("al-log", `<div class="card"><h3>Decisions</h3>${d.alerts.length ? `<table><tr><th>Time</th><th></th><th>By</th><th>About</th><th>Edited</th></tr>
      ${d.alerts.map((e) => { const [w, c] = DEC[e.decision] || [e.decision, ""];
        return `<tr><td>${esc(e.time.slice(11, 16))}</td><td><span class="chip ${c}">${esc(w)}</span></td><td>${esc(e.by)}</td>
          <td>${esc({ surge: "Surge", forecast: "River", lake: "Lake" }[e.about] || e.about)}</td><td>${e.edited ? "yes" : ""}</td></tr>`; }).join("")}</table>`
      : `<p class="note">No decisions yet.</p>`}</div>`);
}
function renderAlertDraft() {
  const a = S.alert, el = $("#al-draft");
  if (!el) return;
  if (!a) { el.innerHTML = `<div class="empty">Write a draft to see it here.</div>`; return; }
  const [sev, cls] = SEV[a.draft.severity] || [a.draft.severity, ""];
  const warns = [...a.flags.map((f) => `<span class="chip warn">Number not in our data: ${esc(f)}</span>`),
    ...a.nepali_warnings.map((w) => `<span class="chip warn">Nepali: ${esc(w)}</span>`)].join("");
  el.innerHTML = `<div class="phone">
      <div class="row"><span class="chip">Draft</span><span class="chip ${cls}">${esc(sev)}</span><span class="spacer"></span><span class="note" style="margin:0">${esc(a.draft.audience)}</span></div>
      ${S.editing ? `<textarea id="a-ne" rows="5" class="ne">${esc(a.ne)}</textarea><textarea id="a-en" rows="4">${esc(a.en)}</textarea>`
        : `<p class="ne-text">${esc(a.ne)}</p><p class="en-text">${esc(a.en)}</p>`}
      <div class="warns" id="a-warns">${warns}</div>
      <div class="row"><button class="btn" data-act="approve">Approve and send</button>
        <button class="btn ghost" data-act="edit">${S.editing ? "Done" : "Edit"}</button>
        <button class="btn bad" data-act="reject">Reject</button>
        <input id="a-why" placeholder="Reason, if rejecting" style="flex:1;min-width:140px"></div>
      <p class="note">${a.draft._source === "claude" ? "Written by Claude." : "Standard wording."} ${esc(a.basis || "")}${a.note ? " " + esc(a.note) : ""}</p></div>`;
}
let recheckTimer;
function recheck() {
  clearTimeout(recheckTimer);
  recheckTimer = setTimeout(async () => {
    const a = S.alert;
    if (!a) return;
    try {
      const c = await api("/api/alert/check", { english: a.en, nepali: a.ne, facts: a.facts });
      Object.assign(a, c);
      const w = $("#a-warns");
      if (w) w.innerHTML = [...a.flags.map((f) => `<span class="chip warn">Number not in our data: ${esc(f)}</span>`),
        ...a.nepali_warnings.map((x) => `<span class="chip warn">Nepali: ${esc(x)}</span>`)].join("");
    } catch (e) { toast(e.message, true); }
  }, 300);
}

/* ---------- resident view ---------- */
function renderResidentShell() {
  document.body.className = "resident";
  $("#app").innerHTML = `<header class="top"><div class="brand">Sajag<small>सजग</small></div>
    <div class="right"><span id="r-sim"></span><label class="row" style="gap:8px"><span class="note" style="margin:0">Your area</span>
      <select id="r-area" aria-label="Your area"></select></label><button class="linklike" data-act="logout">Change</button></div></header>
    <main><div id="r-rivers"></div><div id="r-hero"></div><div class="grid wide-left"><div><div class="card map"><h3 id="r-map-title">Along the river</h3><div id="r-map"></div></div>
      <div class="card map" id="r-nepal-card" style="margin-top:20px"><h3>Map of Nepal</h3><div id="r-nepal"></div></div></div>
      <div><div id="r-msg"></div><div id="r-todo"></div><div id="r-towns"></div><div id="r-help"></div></div></div></main>`;
  Object.keys(cache).forEach((k) => delete cache[k]);
}
function renderResident() {
  const p = S.pub, a = p.alert, towns = p.towns || [];
  const areas = p.map.towns.map((t) => t.place);
  const sel = $("#r-area");
  if (sel && !sel.options.length) sel.innerHTML = areas.map((x) => `<option ${x === S.area ? "selected" : ""}>${esc(x)}</option>`).join("");
  if (!p.rivers.some((r) => r.id === S.river && r.active)) S.river = BT;
  put("r-rivers", riverChips(p.rivers, S.river));
  const bt = S.river === BT;
  ["r-msg", "r-todo", "r-towns"].forEach((k) => { const el = $("#" + k); if (el) el.hidden = !bt; });
  put("r-map-title", bt ? "Along the river" : "Map of Nepal");
  if (!bt) {
    const r = p.rivers.find((x) => x.id === S.river) || {};
    const H = { normal: ["", "No flood warning", "बाढीको चेतावनी छैन"], watch: ["watch", "Flood watch: the river may rise in the next 3 days", "आगामी ३ दिनमा नदी बढ्न सक्छ"],
      danger: ["alert", "The river is above danger level", "नदी खतराको तहमाथि छ"] }[r.status] || ["", "No flood warning", "बाढीको चेतावनी छैन"];
    put("r-hero", `<div class="res-hero ${H[0]}"><h1>${esc(H[1])}</h1><div class="ne">${esc(H[2])}</div>
      <p style="margin:14px 0 0;opacity:.9">${esc(r.name)} river${r.place ? ", " + esc(r.place) : ""}</p></div>`);
    put("r-map", mapNepalSVG(p.rivers, S.river, p.map));
    $("#r-nepal-card").hidden = true;
    put("r-help", `<div class="card"><h3>Emergency numbers</h3><p style="margin:0">Police 100, Ambulance 102</p><p class="ne" style="margin:0;color:var(--muted)">प्रहरी १००, एम्बुलेन्स १०२</p></div>`);
    return;
  }
  put("r-sim", p.simulation ? `<span class="chip simtag">Simulation ${esc(p.clock)}</span>` : "");
  const me = towns.find((t) => t.place === S.area);
  const areaNe = NE[S.area] || S.area;
  let hero;
  if (!a || !me) {
    hero = `<div class="res-hero"><h1>No flood warning</h1><div class="ne">बाढीको चेतावनी छैन</div>
      <p style="margin:14px 0 0;opacity:.9">${esc(S.area)}, Bhotekoshi–Trishuli river</p></div>`;
  } else if (me.status === "hit") {
    hero = `<div class="res-hero hit"><h1>The flood has reached ${esc(S.area)}</h1><div class="ne">${esc(areaNe)}मा बाढी पुगिसक्यो</div>
      <div class="do">Stay on high ground. Don't go back to the river.</div><div class="ne">नदी किनारमा नफर्कनुहोस्।</div></div>`;
  } else {
    hero = `<div class="res-hero alert"><h1>Flood coming to ${esc(S.area)}</h1><div class="ne">${esc(areaNe)}मा बाढी आउँदैछ</div>
      <div class="count">${fmtMin(me.minutes_left)}<small>expected about ${esc(me.eta)}</small></div>
      <div class="do">Go uphill now, away from the river.</div><div class="ne">अहिले नै अग्लो ठाउँमा जानुहोस्।</div></div>`;
  }
  put("r-hero", hero);
  $("#r-nepal-card").hidden = false;
  put("r-nepal", mapNepalSVG(p.rivers, S.river, p.map));
  put("r-map", mapSVG(p.map, a ? towns : [], a ? p.front_km : null, S.area) +
    `<div class="legend"><span><i style="background:#c0392b"></i>flooded</span><span><i style="background:#e08a00"></i>within 1 hour</span>
      <span><i style="background:#e9b949"></i>later</span><span><i style="background:#13708f"></i>no flood</span><span>Approximate positions</span></div>`);
  put("r-msg", a ? `<div class="card msg" style="margin-bottom:16px"><h3>Official alert</h3><p class="ne-text">${esc(a.nepali)}</p>
      <p class="note" style="margin:0 0 6px">${esc(a.english)}</p><span class="chip bad">Sent ${esc(a.sent_at)}</span></div>` : "");
  put("r-todo", a ? `<div class="card" style="margin-bottom:16px"><h3>What to do</h3><ul class="todo">
      ${[["Go uphill now, away from the river.", "तुरुन्तै अग्लो ठाउँमा जानुहोस्।"], ["Don't cross bridges.", "पुल पार नगर्नुहोस्।"],
         ["Help elderly people and children.", "वृद्ध र बालबालिकालाई सहयोग गर्नुहोस्।"], ["Call Police 100 or Ambulance 102.", "प्रहरी १००, एम्बुलेन्स १०२"]]
        .map(([en, ne], i) => `<li><span class="n">${i + 1}</span><span>${esc(en)}<span class="ne">${esc(ne)}</span></span></li>`).join("")}</ul></div>` : "");
  put("r-towns", a && towns.length ? `<div class="card"><h3>Towns along the river</h3><ul class="towns">${towns.map((t) =>
      `<li class="${t.place === S.area ? "me" : ""}"><span>${esc(t.place)}</span><span>${t.status === "hit" ? `<span class="chip bad">flooded</span>`
        : `<span class="chip ${t.status === "soon" ? "warn" : ""}">in ${fmtMin(t.minutes_left)}</span>`}</span></li>`).join("")}</ul></div>` : "");
  put("r-help", !a ? `<div class="card"><h3>Emergency numbers</h3><p style="margin:0">Police 100, Ambulance 102</p><p class="ne" style="margin:0;color:var(--muted)">प्रहरी १००, एम्बुलेन्स १०२</p></div>` : "");
}

/* ---------- polling ---------- */
async function poll() {
  clearTimeout(S.timer);
  try {
    if (S.role === "official") {
      S.admin = await api("/api/admin/state");
      if (!S.station) S.station = Object.keys(S.admin.stations)[0];
      renderAdmin();
    } else if (S.role === "resident") {
      S.pub = await api("/api/public/state");
      renderResident();
    } else return;
  } catch (e) {
    if (S.role) toast(e.message, true);
  }
  const fast = (S.admin && S.admin.sim && S.admin.sim.running) || (S.pub && S.pub.simulation);
  if (S.role) S.timer = setTimeout(poll, fast ? 1500 : 5000);
}

function route() {
  clearTimeout(S.timer);
  if (!MAPDATA) loadMapData();
  const as = new URLSearchParams(location.search).get("as");
  if (as === "resident" && S.role !== "resident") setRole("resident");
  if (S.role === "official" && S.token) { renderAdminShell(); poll(); }
  else if (S.role === "resident") { renderResidentShell(); poll(); }
  else renderLanding();
}

/* ---------- one handler for every action ---------- */
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (!b || b.disabled) return;
  const act = b.dataset.act;
  if (act === "as-resident") { S.area = $("#l-area").value; localStorage.setItem("sajag-area", S.area); setRole("resident"); route(); }
  else if (act === "logout") logout();
  else if (act === "tab") showTab(b.dataset.tab);
  else if (act === "sim-start") busy(b, "Starting...", async () => {
    await api("/api/sim/start", { use_claude: S.useClaude, seconds_per_minute: Number(S.simSpeed) });
    S.alert = null; S.editing = false; renderAlertDraft(); toast("Simulation started. Surge at 08:40."); poll();
  });
  else if (act === "sim-reset") busy(b, "Resetting...", async () => { await api("/api/sim/reset", {}); S.alert = null; renderAlertDraft(); poll(); });
  else if (act === "refresh") busy(b, "Checking...", async () => {
    const f = (S.admin.forecasts || {})[S.river] || S.admin.forecast;
    await api("/api/forecast/refresh", { station: f.station }); poll();
  });
  else if (act === "river") {
    S.river = b.dataset.id;
    ["rv-chips", "rv-band", "rv-peaks", "rv-nepal"].forEach((k) => delete cache[k]);
    if (S.role === "official" && S.admin) renderRivers(S.admin, S.admin.sim || {});
    if (S.role === "resident" && S.pub) { ["r-rivers", "r-hero", "r-map", "r-map-title", "r-help", "r-nepal"].forEach((k) => delete cache[k]); renderResident(); }
  }
  else if (act === "replay") busy(b, "...", async () => { await api("/api/replay", { at: $("#rp-at").value, time: $("#rp-time").value }); poll(); });
  else if (act === "triage") busy(b, "Reading...", async () => { await api("/api/triage", { use_claude: S.useClaude }); poll(); });
  else if (act === "dispatch") {
    const c = S.admin.triage.action.find((x) => x.posts.join(",") === b.dataset.key);
    busy(b, "Saving...", async () => { await api("/api/dispatch", { place: c.place, need: c.need, posts: c.posts }); toast("Logged: team sent."); poll(); });
  }
  else if (act === "alert-src") { S.alertSource = b.dataset.src; delete cache["al-controls"]; renderAlertSide(S.admin); }
  else if (act === "draft") busy(b, "Writing...", async () => {
    const j = await api("/api/alert/draft", { source: S.alertSource, station: S.station, use_claude: S.useClaude });
    S.alert = { ...j, en: j.draft.english, ne: j.draft.nepali }; S.editing = false; renderAlertDraft();
    if (j.note) toast(j.note);
  });
  else if (act === "edit") { S.editing = !S.editing; renderAlertDraft(); }
  else if (act === "approve" || act === "reject") {
    const reason = ($("#a-why") || {}).value || "";
    if (act === "reject" && !reason.trim()) return toast("Add a reason for rejecting.", true);
    const a = S.alert;
    busy(b, "Sending...", async () => {
      await api("/api/alert/decide", { decision: act, reason, english: a.en, nepali: a.ne, draft: a.draft, facts: a.facts });
      S.alert = null; S.editing = false; renderAlertDraft();
      toast(act === "approve" ? "Sent to residents." : "Rejected. Nothing sent."); poll();
    });
  }
});
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.id === "sim-speed") S.simSpeed = t.value;
  else if (t.id === "al-station") S.station = t.value;
  else if (t.id === "r-area") { S.area = t.value; localStorage.setItem("sajag-area", S.area); renderResident(); }
  else if (t.dataset && t.dataset.act === "claude-toggle") {
    S.useClaude = t.checked;
    $$("[data-act=claude-toggle]").forEach((x) => (x.checked = S.useClaude));
    if (S.admin && S.admin.sim && S.admin.sim.running) api("/api/sim/claude", { use_claude: S.useClaude }).catch((err) => toast(err.message, true));
  }
});
document.addEventListener("input", (e) => {
  if (!S.alert) return;
  if (e.target.id === "a-ne") { S.alert.ne = e.target.value; recheck(); }
  if (e.target.id === "a-en") { S.alert.en = e.target.value; recheck(); }
});
route();