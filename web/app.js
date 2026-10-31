"use strict";
const S = { data: null, triage: null, alert: null, sel: {}, useClaude: false, postsMode: "sample", source: "surge",
            station: null, editing: false };
const $ = (q, el = document) => el.querySelector(q);
const $$ = (q, el = document) => [...el.querySelectorAll(q)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtMin = (m) => { m = Math.round(m); const h = Math.floor(m / 60), r = m % 60; return h ? `${h} h ${String(r).padStart(2, "0")} min` : `${r} min`; };
const NEED = { rescue: "Rescue", medical: "Medicine", food_water: "Food and water", shelter: "Shelter",
               infrastructure: "Road or bridge", hazard_warning: "Warning", other: "Other" };
const nice = (name) => String(name || "").replace(" @ ", " at ");
const SEV = { evacuate: ["Evacuate", "bad"], warning: ["Warning", "warn"], watch: ["Watch", "warn"], advisory: ["Advisory", ""] };

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let j = {};
  try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
  return j;
}
function toast(msg, err = false) {
  const t = document.createElement("div");
  t.className = "toast" + (err ? " err" : "");
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), err ? 5000 : 2600);
}
const who = () => $("#name").value.trim();
function needName() {
  if (who()) return true;
  toast("Add your name first.", true);
  $("#name").focus();
  return false;
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
async function busy(btn, label, work) {
  const old = btn.textContent;
  btn.disabled = true; btn.textContent = label;
  try { return await work(); } catch (e) { toast(e.message, true); } finally { btn.disabled = false; btn.textContent = old; }
}

/* ---------- tabs and top bar ---------- */
function showView(v) {
  $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.view === v)));
  $$(".view").forEach((s) => (s.hidden = s.id !== v));
  history.replaceState(null, "", "#" + v);
}
function renderMeta() {
  const d = S.data;
  $("#meta").innerHTML = `Claude $${d.spend.toFixed(3)} of $${d.cap.toFixed(2)}<br>build ${esc(d.build.slice(11))}`;
}

/* ---------- PREDICT ---------- */
function riverChart(hist, danger) {
  if (!hist.length) return "";
  const W = 1000, H = 150, P = 6, qs = hist.map((p) => p.q);
  const max = Math.max(danger * 1.1, ...qs);
  const x = (i) => P + ((W - 2 * P) * i) / Math.max(hist.length - 1, 1);
  const y = (v) => H - P - ((H - 2 * P) * v) / max;
  const line = hist.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.q).toFixed(1)}`).join("");
  const area = `${line}L${x(hist.length - 1).toFixed(1)},${H - P}L${x(0).toFixed(1)},${H - P}Z`;
  const dy = y(danger).toFixed(1);
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="River flow for the last ${hist.length} days and the danger level">
      <path d="${area}" fill="rgba(255,255,255,.16)"/>
      <path d="${line}" fill="none" stroke="#fff" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
      <line x1="0" x2="${W}" y1="${dy}" y2="${dy}" stroke="#fff" stroke-width="1.5" stroke-dasharray="7 6" opacity=".85" vector-effect="non-scaling-stroke"/>
    </svg>
    <div class="row note" style="justify-content:space-between"><span>${esc(hist[0].d)}</span>
      <span>dashed: danger level</span><span>${esc(hist[hist.length - 1].d)}</span></div>`;
}

function bandHTML(f) {
  if (!f) return `<div class="empty">No river forecast yet. Run <code>python train_forecast.py --station trishuli_betrawati</code></div>`;
  const p = f.prediction;
  if (!p) return `<div class="empty">No prediction yet. <button class="btn ghost" id="refresh">Check the river</button></div>`;
  const cls = { NORMAL: "", WARN: "watch", ABOVE_DANGER_NOW: "danger" }[p.status] ?? "";
  const word = { NORMAL: "Normal", WARN: "Flood watch", ABOVE_DANGER_NOW: "Above danger level" }[p.status] ?? p.status;
  const chance = p.probability == null ? "n/a" : `${Math.round(p.probability * 100)}%`;
  const s = f.skill || {}, m = s.model || {}, pr = s.persistence || {};
  const skill = m.total ? `Tested ${esc(f.test_period)}: warned before ${m.warned} of ${m.total} danger crossings. ` +
    `A simple "river already high" rule: ${pr.warned} of ${pr.total}. False alarms: ${Math.round(s.model_false_alarms)} vs ` +
    `${Math.round(s.persistence_false_alarms)} days a year.` : "";
  return `<div class="band ${cls}">
      <div class="band-row">
        <div><div class="status">${esc(word)}</div><div class="where">${esc(nice(f.name))}, ${esc(p.date)}</div></div>
        <div class="stats">
          <div class="stat"><b>${chance}</b><span>chance of flood, 3 days</span></div>
          <div class="stat"><b>${Math.round(p.discharge_m3s)}</b><span>m³/s now</span></div>
          <div class="stat"><b>${Math.round(p.danger_level_m3s)}</b><span>m³/s danger level</span></div>
        </div>
        <button class="btn ghost" id="refresh" style="align-self:flex-start">Refresh</button>
      </div>
      <div class="chart">${riverChart(f.history || [], p.danger_level_m3s)}</div>
      <p class="note">Modelled river flow, not gauge readings. Can't see glacier or avalanche floods. ${skill}</p>
    </div>`;
}

function lakesHTML(lakes) {
  if (!lakes || !lakes.length) return `<div class="card"><h2>Glacial lakes</h2><div class="empty">No lake data yet. Run <code>python ndwi_lakes.py</code></div></div>`;
  return lakes.map((L) => {
    const r = L.summary || {}, sel = S.sel[L.lake] || new Set();
    const trend = r.trend_pct_per_year != null
      ? `${r.area_first_km2.toFixed(2)} → ${r.area_last_km2.toFixed(2)} km² (${esc(r.first.slice(0, 4))}–${esc(r.last.slice(0, 4))})` : "Needs 2 good years";
    const checked = r.human_reviewed ? `<span class="chip ok">Checked by a person</span>` : `<span class="chip warn">Not checked yet</span>`;
    const scenes = L.scenes.map((sc) => {
      const st = sc.human ? (sc.human.decision === "accept" ? "kept" : "dropped") : "";
      const flag = (sc.auto_flags || []).length ? `<span class="flag" title="${esc(sc.auto_flags.join(", "))}"> ⚠</span>` : "";
      return `<button class="scene ${st} ${sel.has(sc.date) ? "on" : ""}" data-lake="${esc(L.lake)}" data-date="${esc(sc.date)}"
                title="${esc(sc.human ? sc.human.decision + " by " + sc.human.by : "not checked")}">
                <b>${esc(sc.date.slice(0, 4))}${flag}</b>${sc.area_km2.toFixed(2)} km²</button>`;
    }).join("");
    const controls = L.reviewable ? `<div class="row">
        <button class="btn" data-act="accept" data-lake="${esc(L.lake)}">Keep</button>
        <button class="btn bad" data-act="reject" data-lake="${esc(L.lake)}">Drop</button>
        <input class="reason" placeholder="Why (optional)" data-reason="${esc(L.lake)}" style="flex:1;min-width:120px">
      </div>` : "";
    const title = L.lake.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
    return `<div class="card lake"><h2>${esc(title)} lake</h2>
        <div class="row" style="margin-bottom:6px"><span class="big">${trend}</span>${checked}</div>
        <div class="scenes">${scenes}</div>${controls}
        <p class="note">Keep a year only if the yellow line follows the whole shore in the picture below.</p></div>`;
  }).join("");
}

function lakeImagesHTML(lakes) {
  return (lakes || []).filter((L) => L.image).map((L) => `<div class="card lake-img">
      <img src="${esc(L.image)}?t=${Date.now()}" alt="Satellite water map with the detected lake outline for each year">
      <p class="note">Blue = water. Yellow = the outline the computer found. ⚠ = the computer is unsure about that year.</p></div>`).join("");
}

function surgeHTML(sg) {
  const opts = sg.places.map((p) => `<option ${p === sg.at ? "selected" : ""}>${esc(p)}</option>`).join("");
  const rows = sg.rows.filter((r) => r.warning_min > 0);
  const max = Math.max(1, ...rows.map((r) => r.warning_min));
  const bars = rows.map((r) => {
    const est = !r.basis.startsWith("observed");
    const extra = sg.sat ? `<small>${fmtMin(r.warning_if_satellite_min)} from space</small>` : `<small>${est ? "≈" : ""}${esc(r.eta)}</small>`;
    return `<div class="name">${esc(r.place)}</div>
      <div class="track"><div class="fill ${est ? "est" : ""}" style="width:${(100 * r.warning_min / max).toFixed(1)}%"></div></div>
      <div class="t">${fmtMin(r.warning_min)}${extra}</div>`;
  }).join("");
  const alarm = sg.silent && sg.silent.alarm
    ? `<div class="alarm">Rasuwagadhi gauge silent for ${sg.silent.silent_min} min. Treat it as a flood.</div>` : "";
  return `<div class="card"><h2>Surge arrival</h2>
      <div class="row">
        <label class="field">Seen at<select id="s-at">${opts}</select></label>
        <label class="field">Time<input id="s-time" value="${esc(sg.time)}" size="6"></label>
        <label class="field">Seen from space (h earlier)<input id="s-sat" type="number" min="0" max="48" step="1" value="${sg.sat || 0}" style="width:90px"></label>
      </div>
      <div class="bars">${bars}</div>${alarm}
      <p class="note">Time to get out, from the real 26 August flood. Striped = estimated between towns.</p></div>`;
}

function renderPredict() {
  const d = S.data;
  $("#predict").innerHTML = bandHTML(d.forecast) +
    `<div class="grid"><div>${surgeHTML(d.surge)}</div><div>${lakesHTML(d.lakes)}</div></div>${lakeImagesHTML(d.lakes)}`;
  const rf = $("#refresh");
  if (rf) rf.onclick = () => busy(rf, "Checking...", async () => {
    const j = await api("/api/forecast/refresh", { station: d.forecast && d.forecast.station });
    S.data.forecast = j.forecast; renderPredict(); toast("River updated.");
  });
  $$(".scene").forEach((b) => (b.onclick = () => {
    const set = S.sel[b.dataset.lake] || (S.sel[b.dataset.lake] = new Set());
    set.has(b.dataset.date) ? set.delete(b.dataset.date) : set.add(b.dataset.date);
    b.classList.toggle("on");
  }));
  $$("[data-act]").forEach((b) => (b.onclick = () => {
    const lake = b.dataset.lake, dates = [...(S.sel[lake] || [])];
    if (!dates.length) return toast("Pick a year first.", true);
    if (!needName()) return;
    busy(b, "Saving...", async () => {
      const reason = $(`[data-reason="${lake}"]`)?.value || "";
      const j = await api("/api/lakes/review", { lake, dates, decision: b.dataset.act, by: who(), reason });
      S.data.lakes = j.lakes; S.sel[lake] = new Set(); renderPredict();
      toast(b.dataset.act === "accept" ? "Kept." : "Dropped.");
    });
  }));
  const upd = debounce(async () => {
    try {
      const q = new URLSearchParams({ at: $("#s-at").value, time: $("#s-time").value, sat: $("#s-sat").value || 0 });
      S.data.surge = await api("/api/surge?" + q);
      const card = $("#s-at").closest(".card");
      const focusId = document.activeElement && document.activeElement.id;
      card.outerHTML = surgeHTML(S.data.surge);
      renderPredictSurgeHandlers();
      if (focusId) $("#" + focusId)?.focus();
    } catch (e) { toast(e.message, true); }
  }, 350);
  window.__surgeUpd = upd;
  renderPredictSurgeHandlers();
}
function renderPredictSurgeHandlers() {
  ["#s-at", "#s-time", "#s-sat"].forEach((q) => { const el = $(q); if (el) el.oninput = el.onchange = () => window.__surgeUpd(); });
}

/* ---------- RESPOND ---------- */
const prettyMatch = (m) => String(m).replace(/\((\w+)\)/, (_, k) => `(${(NEED[k] || k).toLowerCase()})`);
function needCard(c) {
  const key = c.posts.join(",");
  const sent = (S.data.dispatched || []).some((p) => p.join(",") === key);
  const meta = [c.people ? (c.people === 1 ? "1 person" : `${c.people} people`) : "",
    c.households ? (c.households === 1 ? "1 family" : `${c.households} families`) : "",
    ...(c.vulnerable || []).map((v) => v.replace(/_/g, " ")), c.reports > 1 ? `${c.reports} reports` : ""].filter(Boolean).join(", ");
  return `<div class="need u${c.urgency}"><div class="bar"></div>
      <div><h3>${esc(c.place || "Unknown place")}<span>${esc(NEED[c.need] || c.need)}</span></h3>
        <p>${esc(c.summary)}</p><div class="who-meta">${esc(meta)}</div></div>
      <div>${sent ? `<span class="chip ok">Team sent ✓</span>` : `<button class="btn ghost" data-send="${esc(key)}">Mark sent</button>`}</div>
    </div>`;
}
function renderRespond() {
  const t = S.triage;
  const tools = `<div class="row">
      <div class="seg"><button data-mode="sample" aria-pressed="${S.postsMode === "sample"}">Example posts</button>
        <button data-mode="paste" aria-pressed="${S.postsMode === "paste"}">Paste posts</button></div>
      <label class="check"><input type="checkbox" id="r-claude" ${S.useClaude ? "checked" : ""}> Use Claude</label>
      <button class="btn" id="read">Read posts</button>
    </div>
    ${S.postsMode === "paste" ? `<textarea id="posts" rows="6" placeholder="One post per line" style="margin-top:12px">${esc(S.pasted || "")}</textarea>` : ""}`;
  let body = `<div class="empty" style="margin-top:16px">Read posts to see who needs help.</div>`;
  if (t) {
    body = `<div class="row" style="margin-top:16px">
        <span class="chip bad">${t.action.length} places need help</span>
        <span class="chip warn">${t.verify.length} to check first</span>
        <span class="chip">${t.missing.length} missing</span>
        <span class="note" style="margin:0">${t.n} posts (${esc(t.source)}). Example posts are made up.</span></div>
      <div class="cols"><div>${t.action.map(needCard).join("")}</div>
        <div class="side card">
          <h3>Check before acting</h3><ul>${t.verify.map((v) => `<li>${esc(v.summary)}</li>`).join("") || "<li>None</li>"}</ul>
          <h3>Missing people</h3><ul>${t.missing.map((m) => `<li>${esc(m.summary)}</li>`).join("") || "<li>None</li>"}</ul>
          <h3>Offers of help</h3><ul>${t.offers.map((o) => `<li>${esc(o.summary)}${o.matches.length ? `<br><span class="note">Best match: ${esc(prettyMatch(o.matches[0]))}</span>` : ""}</li>`).join("") || "<li>None</li>"}</ul>
          <h3>Official updates</h3><ul>${t.official.map((o) => `<li>${esc(o)}</li>`).join("") || "<li>None</li>"}</ul>
          <p class="note">Ignored: ${t.ignored.map((i) => esc(i.why)).join("; ") || "none"}</p>
        </div></div>`;
  }
  $("#respond").innerHTML = `<h2>Who needs help</h2>${tools}${body}`;
  $$("[data-mode]").forEach((b) => (b.onclick = () => { S.postsMode = b.dataset.mode; renderRespond(); }));
  $("#r-claude").onchange = (e) => { S.useClaude = e.target.checked; };
  const ta = $("#posts"); if (ta) ta.oninput = () => (S.pasted = ta.value);
  $("#read").onclick = (e) => busy(e.target, "Reading...", async () => {
    const text = S.postsMode === "paste" ? (S.pasted || "").trim() : "";
    if (S.postsMode === "paste" && !text) throw new Error("Paste at least one post.");
    S.triage = await api("/api/triage", { use_claude: S.useClaude, text });
    renderRespond();
  });
  $$("[data-send]").forEach((b) => (b.onclick = () => {
    if (!needName()) return;
    const c = S.triage.action.find((x) => x.posts.join(",") === b.dataset.send);
    busy(b, "Saving...", async () => {
      const j = await api("/api/dispatch", { by: who(), place: c.place, need: c.need, posts: c.posts });
      S.data.dispatched = j.dispatched; renderRespond(); toast("Logged: team sent.");
    });
  }));
}

/* ---------- ALERTS ---------- */
function checksHTML(a) {
  const n = a.flags.length ? `<span class="chip warn">Check numbers: ${esc(a.flags.join(", "))}</span>` : `<span class="chip ok">Numbers match our data</span>`;
  const ne = a.nepali_warnings.length ? a.nepali_warnings.map((w) => `<span class="chip warn">Nepali: ${esc(w)}</span>`).join("") : `<span class="chip ok">Nepali spelling looks right</span>`;
  return n + ne;
}
function renderAlerts() {
  const d = S.data, a = S.alert;
  const st = Object.entries(d.stations).map(([k, v]) => `<option value="${esc(k)}" ${k === S.station ? "selected" : ""}>${esc(nice(v))}</option>`).join("");
  let card = `<div class="empty">Write a draft to see it here.</div>`;
  if (a) {
    const [sev, cls] = SEV[a.draft.severity] || [a.draft.severity, ""];
    card = `<div class="phone">
        <div class="row" style="justify-content:space-between"><span class="chip ${cls} sev">${esc(sev)}</span>
          <span class="note" style="margin:0">${esc(a.draft.audience)}</span></div>
        ${S.editing
          ? `<textarea id="a-ne" rows="4" style="font-family:var(--nepali)">${esc(a.ne)}</textarea><textarea id="a-en" rows="3">${esc(a.en)}</textarea>`
          : `<p class="ne">${esc(a.ne)}</p><p class="en">${esc(a.en)}</p>`}
        <div class="checks" id="a-checks">${checksHTML(a)}</div>
        <div class="row">
          <button class="btn" id="a-ok">Approve</button>
          <button class="btn ghost" id="a-edit">${S.editing ? "Done editing" : "Edit"}</button>
          <button class="btn bad" id="a-no">Reject</button>
          <input class="reason" id="a-why" placeholder="Reason, if rejecting" style="flex:1;min-width:140px">
        </div>
        <p class="note">${a.draft._source === "claude" ? "Written by Claude." : "Standard wording."} ${esc(a.draft.uncertainty || "")}${a.note ? " " + esc(a.note) : ""}</p>
      </div>`;
  }
  const DEC = { approve: ["Approved", "ok"], reject: ["Rejected", "bad"] };
  const log = `<div class="card"><h2>Decisions</h2>${d.alerts.length ? `<table>
      <tr><th>Time</th><th></th><th>By</th><th>About</th><th>Edited</th></tr>
      ${d.alerts.map((e) => { const [w, c] = DEC[e.decision] || [e.decision, ""];
        return `<tr><td>${esc(e.time.slice(11, 16))}</td><td><span class="chip ${c}">${esc(w)}</span></td><td>${esc(e.by)}</td>
        <td>${esc({ surge: "Surge", forecast: "River", lake: "Lake" }[e.about] || e.about)}</td><td>${e.edited ? "yes" : ""}</td></tr>`; }).join("")}</table>`
      : `<p class="note">No decisions yet.</p>`}
      <p class="note">Nothing is sent automatically. This demo never sends.</p></div>`;
  $("#alerts").innerHTML = `<h2>Alert</h2><div class="row">
      <div class="seg">${[["surge", "Surge"], ["forecast", "River"], ["lake", "Lake"]].map(([k, v]) =>
        `<button data-src="${k}" aria-pressed="${S.source === k}">${v}</button>`).join("")}</div>
      ${S.source === "forecast" ? `<select id="a-st">${st}</select>` : ""}
      <label class="check"><input type="checkbox" id="a-claude" ${S.useClaude ? "checked" : ""}> Use Claude</label>
      <button class="btn" id="a-draft">Write draft</button></div>
    <div class="cols" style="grid-template-columns:1.2fr 1fr">${card}${log}</div>`;
  $$("[data-src]").forEach((b) => (b.onclick = () => { S.source = b.dataset.src; renderAlerts(); }));
  const sel = $("#a-st"); if (sel) { S.station = sel.value; sel.onchange = () => (S.station = sel.value); }
  $("#a-claude").onchange = (e) => { S.useClaude = e.target.checked; };
  $("#a-draft").onclick = (e) => busy(e.target, "Writing...", async () => {
    const j = await api("/api/alert/draft", { source: S.source, station: S.station, use_claude: S.useClaude });
    S.alert = { ...j, en: j.draft.english, ne: j.draft.nepali }; S.editing = false;
    renderAlerts(); if (j.note) toast(j.note);
  });
  if (!a) return;
  const recheck = debounce(async () => {
    try {
      const c = await api("/api/alert/check", { english: a.en, nepali: a.ne, facts: a.facts });
      Object.assign(a, c); $("#a-checks").innerHTML = checksHTML(a);
    } catch (e) { toast(e.message, true); }
  }, 300);
  const ne = $("#a-ne"), en = $("#a-en");
  if (ne) ne.oninput = () => { a.ne = ne.value; recheck(); };
  if (en) en.oninput = () => { a.en = en.value; recheck(); };
  $("#a-edit").onclick = () => { S.editing = !S.editing; renderAlerts(); };
  const decide = (decision, btn) => {
    if (!needName()) return;
    const reason = $("#a-why").value.trim();
    if (decision === "reject" && !reason) return toast("Add a reason for rejecting.", true);
    busy(btn, "Saving...", async () => {
      const j = await api("/api/alert/decide", { decision, by: who(), reason, english: a.en, nepali: a.ne, draft: a.draft, facts: a.facts });
      S.data.alerts = j.alerts; S.alert = null; S.editing = false; renderAlerts();
      toast(decision === "approve" ? "Approved. Ready to send." : "Rejected. Nothing sent.");
    });
  };
  $("#a-ok").onclick = (e) => decide("approve", e.target);
  $("#a-no").onclick = (e) => decide("reject", e.target);
}

/* ---------- REBUILD ---------- */
function renderRebuild() {
  $("#rebuild").innerHTML = `<div class="card" style="max-width:640px"><h2>Where is it safe to rebuild?</h2>
      <p>The same satellite pictures can show new landslide scars and where the water went, so a family can see the risk to their plot. Whether to move stays their decision.</p>
      <span class="chip">Not built yet</span></div>`;
}

/* ---------- start ---------- */
async function load() {
  try {
    S.data = await api("/api/state");
  } catch (e) {
    $("#predict").innerHTML = `<div class="empty">Can't reach the Sajag server. Is <code>python server.py</code> running?<br>${esc(e.message)}</div>`;
    return;
  }
  S.useClaude = S.data.has_key;
  S.triage = S.data.triage;
  S.station = Object.keys(S.data.stations)[0];
  renderMeta(); renderPredict(); renderRespond(); renderAlerts(); renderRebuild();
}
$("#name").value = localStorage.getItem("sajag-name") || "";
$("#name").oninput = (e) => localStorage.setItem("sajag-name", e.target.value);
$$(".tabs button").forEach((b) => (b.onclick = () => showView(b.dataset.view)));
showView((location.hash || "#predict").slice(1).replace(/[^a-z]/g, "") || "predict");
load();
