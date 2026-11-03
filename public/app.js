// Kasparro Visibility Review: single-page client over /api. Every permission is enforced by the server;
// the UI only hides actions a role cannot take.
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ss = {
  get(k, d = null) { try { const v = sessionStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch { /* storage may be blocked */ } },
  del(k) { try { sessionStorage.removeItem(k); } catch { /* ignore */ } },
};

// ---------------------------------------------------------------- icons
const P = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
  file: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  code: '<path d="m8 8-5 4 5 4M16 8l5 4-5 4M14 4l-4 16"/>',
  swap: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
  logout: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="m5 12 5 5L20 7"/>',
  alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  upload: '<path d="M12 21V9M7 14l5-5 5 5M5 3h14"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m14 6 4 4"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  play: '<path d="m7 4 13 8-13 8z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13L22 12v6a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-6z"/>',
  link: '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  back: '<path d="M19 12H5M11 18l-6-6 6-6"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  github: '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
  linkedin: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 10v7M8 7v.01M12 17v-4a2 2 0 0 1 4 0v4M12 10v7"/>',
};

// ---------------------------------------------------------------- author credit (sidebar, login, API reference)
const AUTHOR = { name: "Samarth Patel", portfolio: "https://samp231004.github.io/Portfolio/",
  github: "https://github.com/SamP231004", linkedin: "https://www.linkedin.com/in/samp231004/" };
function paintCredits() {
  $$("[data-credit]").forEach((el) => {
    el.innerHTML = `<span>Built by <a href="${AUTHOR.portfolio}" target="_blank" rel="noopener">${AUTHOR.name}</a></span>
      <span class="socials">
        <a href="${AUTHOR.portfolio}" target="_blank" rel="noopener" aria-label="Portfolio" data-tip="Portfolio">${icon("globe")}</a>
        <a href="${AUTHOR.github}" target="_blank" rel="noopener" aria-label="GitHub" data-tip="GitHub">${icon("github")}</a>
        <a href="${AUTHOR.linkedin}" target="_blank" rel="noopener" aria-label="LinkedIn" data-tip="LinkedIn">${icon("linkedin")}</a></span>`;
  });
}
const icon = (n) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${P[n] || ""}</svg>`;
function hydrateIcons(root = document) { $$("i[data-icon]", root).forEach((el) => { if (!el.firstChild) el.innerHTML = icon(el.dataset.icon); }); }

// ---------------------------------------------------------------- constants & formatting
const ENGINES = { aimode: "Google AI Mode", chatgpt: "ChatGPT", gemini: "Gemini" };
const ENGINE_ORDER = ["aimode", "chatgpt", "gemini"];
const engineDot = (e) => `<span class="eng"><span class="dot" style="background:var(--eng-${esc(e)})"></span>${esc(ENGINES[e] || e)}</span>`;
const pct = (k, n) => (n ? Math.round((100 * k) / n) : 0);
const rateText = (r) => (r && r.n ? `${r.k}/${r.n}` : "–");
const ciText = (r) => (r && r.ci95 ? `95% CI ${Math.round(r.ci95[0] * 100)}–${Math.round(r.ci95[1] * 100)}%` : "");
const fmtCat = (c) => String(c || "").split("|").pop().replace(/_/g, " ");
function ago(iso) {
  if (!iso) return "–";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
const STATE_BADGE = {
  draft: ["", "Draft"], submitted: ["warn", "In review"], approved: ["good", "Approved"], rejected: ["crit", "Rejected"],
};
const stateBadge = (s) => { const [k, l] = STATE_BADGE[s] || ["", s]; return `<span class="badge ${k}"><span class="dot ${k === "good" ? "ok" : k}"></span>${esc(l)}</span>`; };
const STATUS_BADGE = { ok: ["good", "OK"], needs_review: ["warn", "Needs review"], failed: ["crit", "Failed"], skipped: ["", "Skipped"], pending: ["info", "Pending"] };
const statusBadge = (s) => { const [k, l] = STATUS_BADGE[s] || ["", s]; return `<span class="badge ${k}"><span class="dot ${k === "good" ? "ok" : k}"></span>${esc(l)}</span>`; };
const modeBadge = (mode, verified) => `<span class="badge ${verified ? "good" : "outline"}" data-tip="${verified ? "Labels come from a real model run (local/live, or a replay of recorded real-model outputs)" : "Keyless stub: demonstrates mechanics only; model quality is unverified"}">${icon(verified ? "shield" : "info")}${esc(mode)}${verified ? " · real model" : " · unverified"}</span>`;

// ---------------------------------------------------------------- state
const S = {
  token: ss.get("kvis_token", ""), tokens: ss.get("kvis_tokens", {}), me: null, demo: [],
  analyses: null, analysisId: ss.get("kvis_analysis", null), cache: {},
};

// ---------------------------------------------------------------- api
async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (S.token && !opts.noAuth) headers.Authorization = "Bearer " + S.token;
  const res = await fetch("/api" + path, { ...opts, headers });
  let body = null;
  try { body = await res.json(); } catch { body = { error: { code: "NON_JSON", message: res.statusText } }; }
  if (!res.ok) {
    const e = new Error(body?.error?.message || res.statusText);
    Object.assign(e, { status: res.status, code: body?.error?.code, details: body?.error?.details });
    if (res.status === 401 && S.me && !opts.noAuth) { signOut("Your session is no longer valid. Please sign in again."); }
    throw e;
  }
  return body;
}

// ---------------------------------------------------------------- toasts & tooltip
function toast(kind, title, msg = "", code = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `<span class="t-icon">${icon(kind === "good" ? "check" : kind === "crit" ? "alert" : "info")}</span>
    <div><strong>${esc(title)}</strong>${msg ? `<div class="muted">${esc(msg)}</div>` : ""}${code ? `<code>${esc(code)}</code>` : ""}</div>`;
  $("#toasts").appendChild(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 260); }, kind === "crit" ? 6500 : 4000);
}
const toastErr = (e, title = "Request refused") => toast("crit", title, e.message, e.code ? `${e.status} ${e.code}` : "");
document.addEventListener("mouseover", (ev) => {
  const t = ev.target.closest("[data-tip]");
  const tip = $("#tip");
  if (!t) { tip.hidden = true; return; }
  tip.textContent = t.dataset.tip; tip.hidden = false;
});
document.addEventListener("mousemove", (ev) => {
  const tip = $("#tip");
  if (tip.hidden) return;
  const x = Math.min(ev.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
  const y = ev.clientY + 16 + tip.offsetHeight > window.innerHeight ? ev.clientY - tip.offsetHeight - 10 : ev.clientY + 16;
  tip.style.left = x + "px"; tip.style.top = y + "px";
});

// ---------------------------------------------------------------- theme
function currentTheme() {
  const t = document.documentElement.dataset.theme;
  if (t) return t;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
function paintThemeButtons() { $$('[data-action="theme"]').forEach((b) => { b.innerHTML = icon(currentTheme() === "dark" ? "sun" : "moon"); b.title = "Toggle light/dark"; }); }
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest('[data-action="theme"]');
  if (!btn) return;
  const next = currentTheme() === "dark" ? "light" : "dark";
  const apply = () => {
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("kvis_theme", next); } catch { /* ignore */ }
    paintThemeButtons();
  };
  // reveal the new theme as a circle growing from the button that was clicked
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return apply();
  const r = btn.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(apply).ready.then(() => {
    document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
      { duration: 620, easing: "cubic-bezier(0.2, 0.7, 0.2, 1)", pseudoElement: "::view-transition-new(root)" });
  });
});

// ---------------------------------------------------------------- auth
function readLinkTokens() {
  const p = new URLSearchParams(location.hash.slice(1));
  if (!p.has("token") && !p.has("analyst") && !p.has("reviewer")) return false;
  for (const r of ["analyst", "reviewer"]) if (p.get(r)) S.tokens[r] = p.get(r);
  S.token = p.get("token") || p.get("analyst") || p.get("reviewer");
  ss.set("kvis_token", S.token); ss.set("kvis_tokens", S.tokens);
  history.replaceState(null, "", location.pathname + location.search + "#/overview");
  return true;
}

async function showLogin(message) {
  $("#app").hidden = true; $("#login").hidden = false;
  paintThemeButtons();
  if (message) { $("#lgError").textContent = message; $("#lgError").hidden = false; }
  try {
    const d = await api("/auth/demo", { noAuth: true });
    S.demo = d.enabled ? d.accounts : [];
  } catch { S.demo = []; }
  $("#demoBlock").hidden = !S.demo.length;
  $("#demoAccounts").innerHTML = S.demo.map((a) => `
    <button class="demo-acct" type="button" data-user="${esc(a.username)}" data-pass="${esc(a.password)}">
      <span class="avatar ${a.role === "reviewer" ? "reviewer" : ""}">${a.role === "reviewer" ? "R" : "A"}</span>
      <span><strong>${a.role === "reviewer" ? "Reviewer" : "Analyst"} demo</strong>
        <span class="cred">${esc(a.username)} / ${esc(a.password)}</span><br>
        <span class="faint small">${a.role === "reviewer" ? "Approve or reject submitted reports" : "Analyse, edit, submit and export reports"}</span></span>
      <span class="go" aria-hidden="true">${icon("arrow")}</span>
    </button>`).join("");
  $$(".demo-acct svg").forEach((s) => { s.style.width = "16px"; s.style.height = "16px"; });
  $$(".demo-acct").forEach((b) => b.onclick = () => passwordLogin(b.dataset.user, b.dataset.pass, b));
}

async function passwordLogin(username, password, btn) {
  const target = btn || $("#lgSubmit");
  const old = target.innerHTML;
  target.disabled = true;
  if (!btn) target.innerHTML = '<span class="spin"></span> Signing in';
  $("#lgError").hidden = true;
  try {
    const r = await api("/auth/login", { method: "POST", noAuth: true, body: JSON.stringify({ username, password }) });
    S.tokens[r.role] = r.token; ss.set("kvis_tokens", S.tokens);
    await useToken(r.token);
  } catch (e) {
    $("#lgError").textContent = e.status === 401 ? "Username or password is incorrect." : e.message;
    $("#lgError").hidden = false;
  } finally { target.disabled = false; target.innerHTML = old; }
}

async function useToken(token) {
  S.token = token; ss.set("kvis_token", token);
  try { S.me = await api("/me"); }
  catch { S.me = null; S.token = ""; ss.del("kvis_token"); return showLogin("That token was not recognised."); }
  S.tokens[S.me.role] = token; ss.set("kvis_tokens", S.tokens);
  enterApp();
}

function signOut(message) {
  S.token = ""; S.me = null; S.tokens = {}; S.cache = {};
  ss.del("kvis_token"); ss.del("kvis_tokens");
  closeDrawer(); closeModal();
  showLogin(message);
}

$("#loginForm").addEventListener("submit", (ev) => { ev.preventDefault(); passwordLogin($("#lgUser").value, $("#lgPass").value); });
$("#tokenForm").addEventListener("submit", (ev) => { ev.preventDefault(); if ($("#tokenInput").value.trim()) useToken($("#tokenInput").value.trim()); });
$("#signOut").onclick = () => signOut();
$("#switchRole").onclick = async () => {
  const other = S.me.role === "analyst" ? "reviewer" : "analyst";
  if (S.tokens[other]) return useToken(S.tokens[other]);
  const acct = S.demo.find((a) => a.role === other);
  if (acct) {
    const r = await api("/auth/login", { method: "POST", noAuth: true, body: JSON.stringify({ username: acct.username, password: acct.password }) });
    S.tokens[other] = r.token; return useToken(r.token);
  }
};

function enterApp() {
  $("#login").hidden = true; $("#app").hidden = false;
  const role = S.me.role;
  $("#userActor").textContent = S.me.actor;
  $("#userRole").textContent = role; $("#userRole").className = `role-badge ${role}`;
  $("#avatar").textContent = role === "reviewer" ? "R" : "A"; $("#avatar").className = `avatar ${role}`;
  const other = role === "analyst" ? "reviewer" : "analyst";
  const canSwitch = Boolean(S.tokens[other] || S.demo.find((a) => a.role === other));
  $("#switchRole").hidden = !canSwitch;
  $("#switchRole").innerHTML = `${icon("swap")}<span>Switch to ${other} view</span>`;
  hydrateIcons(); paintThemeButtons();
  if (!location.hash.startsWith("#/")) location.hash = "#/overview"; else route();
}

// ---------------------------------------------------------------- shell & router
$("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");
window.addEventListener("hashchange", () => { if (readLinkTokens()) return useToken(S.token); if (S.me) route(); });
function setHeader(title, sub = "", ctx = "") { $("#pageTitle").textContent = title; $("#pageSub").textContent = sub; $("#topCtx").innerHTML = ctx; hydrateIcons($("#topCtx")); }
function setView(html) { const v = $("#view"); v.innerHTML = html; hydrateIcons(v); v.scrollTop = 0; window.scrollTo({ top: 0 }); }
function loading() { setView(`<div class="grid kpis">${'<div class="card tile"><div class="skel" style="height:12px;width:60%"></div><div class="skel" style="height:28px;width:40%;margin-top:10px"></div></div>'.repeat(4)}</div>
  <div class="card card-pad section"><div class="skel" style="height:180px"></div></div>`); }

async function route() {
  const [view, arg] = location.hash.replace(/^#\//, "").split("/");
  $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  $("#sidebar").classList.remove("open");
  closeDrawer();
  try {
    if (view === "responses") return await viewResponses();
    if (view === "reports" && arg) return await viewReport(arg);
    if (view === "reports") return await viewReports();
    if (view === "data") return await viewData();
    if (view === "activity") return await viewActivity();
    return await viewOverview();
  } catch (e) {
    if (e.status !== 401) setView(`<div class="card empty">${icon("alert")}<h3>Could not load this page</h3><p>${esc(e.message)}</p></div>`);
  }
}

// ---------------------------------------------------------------- analyses
async function loadAnalyses(force = false) {
  if (S.analyses && !force) return S.analyses;
  S.analyses = await api("/analyses");
  const done = S.analyses.filter((a) => a.status !== "partial");
  const verified = done.filter((a) => ["replay", "local", "live"].includes(a.llm_mode));
  if (!S.analyses.find((a) => a.analysis_id === S.analysisId)) S.analysisId = (verified[0] || done[0] || S.analyses[0] || {}).analysis_id || null;
  ss.set("kvis_analysis", S.analysisId);
  return S.analyses;
}
async function getAnalysis(id, results = false) {
  const key = `${id}|${results}`;
  if (!S.cache[key]) S.cache[key] = await api(`/analyses/${id}${results ? "?include=results" : ""}`);
  return S.cache[key];
}
// human labels for analysis runs: "Qwen2.5 7B" + "Recorded real-model run · 3 Nov, 12:05"
const isReal = (mode) => ["replay", "local", "live"].includes(mode);
function prettyModel(a) {
  const id = String(a.model_id || "").replace(/^replay:/, "").replace(/^kvis-/, "");
  if (!id || id.startsWith("stub")) return "Heuristic stub";
  if (id === "empty") return "No recordings";
  return id.split(/[-:]/).map((p) => /^\d+(\.\d+)?[bm]$/i.test(p) ? p.toUpperCase() : p.charAt(0).toUpperCase() + p.slice(1)).join(" ");
}
const MODE_DESC = { replay: "Recorded real-model run", local: "Local model run", live: "Hosted model run", stub: "Keyless stub · mechanics only" };
const when = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–");
function analysisPicker() {
  if (!S.analyses?.length) return "";
  const cur = S.analyses.find((a) => a.analysis_id === S.analysisId) || S.analyses[0];
  const item = (a) => `<button class="pick-item ${a.analysis_id === cur.analysis_id ? "on" : ""}" role="option" aria-selected="${a.analysis_id === cur.analysis_id}" data-pick="${esc(a.analysis_id)}">
      <span class="pick-dot ${isReal(a.llm_mode) ? "real" : ""}"></span>
      <span class="pick-text"><strong>${esc(prettyModel(a))}</strong><span>${esc(MODE_DESC[a.llm_mode] || a.llm_mode)} · ${esc(when(a.started_at))}</span></span>
      ${a.analysis_id === cur.analysis_id ? `<span class="pick-check">${icon("check")}</span>` : ""}</button>`;
  return `<div class="picker" id="anPicker">
    <button class="picker-btn" id="anPickBtn" aria-haspopup="listbox" aria-expanded="false">
      <span class="pick-dot ${isReal(cur.llm_mode) ? "real" : ""}"></span>
      <span class="pick-text"><strong>${esc(prettyModel(cur))}</strong><span>${esc(MODE_DESC[cur.llm_mode] || cur.llm_mode)} · ${esc(when(cur.started_at))}</span></span>
      <span class="pick-chev">${icon("chevron")}</span></button>
    <div class="picker-menu" role="listbox" hidden><div class="picker-head">Analysis run</div>${S.analyses.map(item).join("")}</div></div>`;
}
function bindPicker() {
  const root = $("#anPicker"); if (!root) return;
  const btn = $("#anPickBtn"), menu = $(".picker-menu", root);
  const close = () => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); document.removeEventListener("click", outside); };
  const outside = (ev) => { if (!root.contains(ev.target)) close(); };
  btn.onclick = () => { if (menu.hidden) { menu.hidden = false; btn.setAttribute("aria-expanded", "true"); setTimeout(() => document.addEventListener("click", outside)); } else close(); };
  $$("[data-pick]", root).forEach((b) => b.onclick = () => { close(); if (b.dataset.pick !== S.analysisId) { S.analysisId = b.dataset.pick; ss.set("kvis_analysis", S.analysisId); route(); } });
}
function noAnalysis() {
  setHeader("Overview", "No analysis yet");
  setView(`<div class="card empty">${icon("inbox")}<h3>No analysis has been run yet</h3>
    <p>Import the dataset and run an analysis from the Data page.</p><a class="btn primary" href="#/data">Go to Data</a></div>`);
}

// ---------------------------------------------------------------- charts (plain HTML, one baseline, thin bars)
function groupedBars(groups) {
  // groups: [{title, rows:[{key,label,color,k,n,ci}]}]
  const legend = `<div class="legend">${ENGINE_ORDER.map((e) => `<span><span class="swatch" style="background:var(--eng-${e})"></span>${ENGINES[e]}</span>`).join("")}</div>`;
  const body = groups.map((g) => `<div class="bar-group"><h4>${esc(g.title)}</h4>${g.rows.map((r) => {
    const p = r.n ? (100 * r.k) / r.n : 0;
    const tip = `${g.title} · ${r.label}: ${r.k}/${r.n} (${Math.round(p)}%)${r.ci ? ` · 95% CI ${Math.round(r.ci[0] * 100)}–${Math.round(r.ci[1] * 100)}%` : ""}`;
    return `<div class="bar-row"><span class="lbl">${esc(r.label)}</span>
      <span class="bar-track"><span class="bar-fill" data-w="${p.toFixed(1)}" style="background:${r.color}"></span><span class="bar-hit" data-tip="${esc(tip)}"></span></span>
      <span class="val">${r.k}/${r.n}</span></div>`;
  }).join("")}</div>`).join("");
  return `${legend}<div class="bars" style="margin-top:14px">${body}</div>`;
}
function singleBars(rows, color = "var(--bar)") {
  const max = Math.max(1, ...rows.map((r) => r.v));
  return `<div class="bars" style="gap:4px">${rows.map((r) => `<div class="bar-row" style="grid-template-columns:132px minmax(0,1fr) 40px">
    <span class="lbl" title="${esc(r.label)}">${esc(r.label)}</span>
    <span class="bar-track"><span class="bar-fill" data-w="${((100 * r.v) / max).toFixed(1)}" style="background:${color}"></span><span class="bar-hit" data-tip="${esc(r.tip || `${r.label}: ${r.v}`)}"></span></span>
    <span class="val">${r.v}</span></div>`).join("")}</div>`;
}
function animateBars() { requestAnimationFrame(() => requestAnimationFrame(() => { $$("[data-w]").forEach((el) => { el.style.width = el.dataset.w + "%"; }); })); }
function meter(r) {
  const p = r && r.n ? (100 * r.k) / r.n : 0;
  return `<div class="meter" data-tip="${esc(`${rateText(r)}${r?.ci95 ? " · " + ciText(r) : ""}`)}"><span data-w="${p.toFixed(1)}"></span></div>`;
}
const fmtIdx = (v) => (v == null ? "n/a" : Number(v).toFixed(1));

// ---------------------------------------------------------------- overview
async function viewOverview() {
  setHeader("Overview", "Loading…"); loading();
  await loadAnalyses();
  if (!S.analysisId) return noAnalysis();
  const a = await getAnalysis(S.analysisId);
  const sc = a.scores;
  setHeader("Overview", `Snapshot of 150 archived answers · captured 31 Jul 2026`, analysisPicker());
  bindPicker();
  if (!sc) { setView(`<div class="card empty">${icon("info")}<h3>This analysis is still running</h3><p>Continue it from the Data page.</p></div>`); return; }
  const B = sc.by_segment.branded, U = sc.by_segment.unbranded;
  const tile = (label, r, sub) => `<div class="card tile"><span class="tile-label">${esc(label)}</span>
    <span class="tile-value">${r && r.n ? pct(r.k, r.n) + "%" : "–"}<small>${rateText(r)}</small></span>${meter(r)}<span class="tile-sub">${esc(sub || ciText(r))}</span></div>`;
  const idx = (m) => m.visibility_index.point == null ? `n/a <small>${esc(m.visibility_index.reason)}</small>` : `${fmtIdx(m.visibility_index.point)}<small>/100</small>`;
  const engRows = (metric) => ENGINE_ORDER.map((e) => { const m = sc.by_segment_engine[`branded|${e}`]; const r = m?.rates[metric]; return { label: ENGINES[e], color: `var(--eng-${e})`, k: r?.k || 0, n: r?.n || 0, ci: r?.ci95 }; });
  const comps = Object.entries(sc.competitor_mentions_valid_responses?.unbranded || {}).slice(0, 10)
    .map(([name, v]) => ({ label: name, v, tip: `${name}: named in ${v} of ${U.valid} valid discovery answers` }));
  const counts = a.counts;
  const segRows = [];
  for (const seg of ["branded", "unbranded"]) {
    segRows.push(`<tr class="group"><td colspan="9">${seg === "branded" ? "Prompts that name Kasparro (branded, 25 prompts)" : "Discovery prompts that do not name Kasparro (unbranded, 25 prompts)"}</td></tr>`);
    for (const e of ENGINE_ORDER) {
      const m = sc.by_segment_engine[`${seg}|${e}`]; if (!m) continue;
      segRows.push(`<tr><td>${engineDot(e)}</td><td class="n">${m.valid}/${m.eligible}</td><td class="n">${m.needs_review}</td><td class="n">${m.failed}</td>
        <td class="n">${rateText(m.rates.inclusion)}</td><td class="n">${rateText(m.rates.recommendation)}</td><td class="n">${rateText(m.rates.negative)}</td>
        <td class="n">${rateText(m.rates.entity_confusion)}</td><td class="n">${fmtIdx(m.visibility_index.point)}</td></tr>`);
    }
  }
  setView(`
    <div class="notice ${a.model_quality_verified ? "good" : "warn"}">${icon(a.model_quality_verified ? "shield" : "info")}
      <div>${a.model_quality_verified
        ? `Labels come from <b>${esc(a.model_id)}</b> (${esc(a.execution_mode)}). Every model label is checked against a verbatim quote; disagreements go to review, failures are excluded from denominators.`
        : `This analysis ran in <b>${esc(a.execution_mode)}</b> mode: it demonstrates the mechanics, but its semantic labels are not model-quality results.`}
        <span class="faint"> · ${counts.ok} ok · ${counts.needs_review} needs review · ${counts.failed} failed · ${counts.skipped} skipped of ${counts.eligible}</span></div></div>

    <div class="card hero section">
      <div>
        <div class="hero-label">Discovery inclusion: answers to questions that don't name Kasparro</div>
        <div class="hero-value">${rateText(U.rates.inclusion)}<small>${U.rates.inclusion.n ? pct(U.rates.inclusion.k, U.rates.inclusion.n) + "%" : ""}</small></div>
        <p class="hero-note">When buyers ask for AI-visibility tools without naming Kasparro, none of the three engines mention it. When the question names Kasparro, it is included almost every time. Branded and discovery results are never pooled.</p>
      </div>
      <div class="hero-side">
        <div><div class="row small"><span>Discovery prompts</span><span class="spacer"></span><b class="num">${rateText(U.rates.inclusion)}</b></div>${meter(U.rates.inclusion)}</div>
        <div><div class="row small"><span>Prompts naming Kasparro</span><span class="spacer"></span><b class="num">${rateText(B.rates.inclusion)}</b></div>${meter(B.rates.inclusion)}</div>
        <div class="row small faint"><span>Visibility index · branded ${idx(B).replace(/<[^>]+>/g, " ")} · discovery ${idx(U).replace(/<[^>]+>/g, " ")}</span></div>
      </div>
    </div>

    <div class="section-title"><h2>When the question names Kasparro</h2><span class="muted small">valid branded answers; needs-review and failed excluded</span></div>
    <div class="grid kpis">
      ${tile("Recommended", B.rates.recommendation)}
      ${tile("Negative characterisation", B.rates.negative)}
      ${tile("Mixed up with another product", B.rates.entity_confusion)}
      ${tile("Cites kasparro.com", B.rates.owned_citation)}
      <div class="card tile"><span class="tile-label">Visibility index (branded)</span><span class="tile-value">${idx(B)}</span>
        <span class="tile-sub">bounds ${fmtIdx(B.visibility_index.low)}–${fmtIdx(B.visibility_index.high)} · coverage ${Math.round((B.coverage || 0) * 100)}%</span></div>
    </div>

    <div class="grid two section">
      <div class="card"><div class="card-head"><div><h2>Engines compared on branded prompts</h2><p class="muted">Same 25 prompts per engine · hover a bar for the 95% CI</p></div></div>
        <div class="card-pad">${groupedBars([
          { title: "Kasparro included", rows: engRows("inclusion") },
          { title: "Recommended", rows: engRows("recommendation") },
          { title: "Negative characterisation", rows: engRows("negative") },
          { title: "Confused with another product", rows: engRows("entity_confusion") }])}</div></div>
      <div class="card"><div class="card-head"><div><h2>Who appears instead in discovery answers</h2><p class="muted">Named alternatives across ${U.valid} valid unbranded answers</p></div></div>
        <div class="card-pad">${comps.length ? singleBars(comps) : '<p class="muted">No competitors recorded.</p>'}</div></div>
    </div>

    <div class="card section"><div class="card-head"><div><h2>Segment × engine</h2><p class="muted">k/n of valid responses · scoring ${esc(sc.scoring_version)}</p></div>
      <span class="spacer"></span><a class="btn sm" href="#/responses">${icon("list")}Inspect responses</a></div>
      <div class="table-wrap"><table class="t"><thead><tr><th>Engine</th><th class="n">Valid / eligible</th><th class="n">Needs review</th><th class="n">Failed</th>
        <th class="n">Included</th><th class="n">Recommended</th><th class="n">Negative</th><th class="n">Confused</th><th class="n">Index</th></tr></thead>
        <tbody>${segRows.join("")}</tbody></table></div>
      <div class="card-pad small faint" style="border-top:1px solid var(--line)">${esc(sc.formula)}. ${esc(sc.denominator_rule)}.</div></div>

    <div class="card section"><div class="card-head"><div><h2>By prompt category</h2><p class="muted">All engines · categories assigned from the question text (${esc(a.versions.categories)})</p></div></div>
      <div class="table-wrap"><table class="t"><thead><tr><th>Category</th><th class="n">Prompts × engines</th><th class="n">Valid</th><th class="n">Needs review</th>
        <th class="n">Included</th><th class="n">Recommended</th><th class="n">Negative</th><th class="n">Confused</th><th class="n">Index</th></tr></thead>
        <tbody>${["branded", "unbranded"].map((seg) => `<tr class="group"><td colspan="9">${seg === "branded" ? "Prompts that name Kasparro" : "Discovery prompts"}</td></tr>` +
          Object.entries(sc.by_category).filter(([k]) => k.startsWith(seg + "|")).map(([k, m]) => `<tr><td>${esc(fmtCat(k))}</td>
            <td class="n">${m.eligible}</td><td class="n">${m.valid}</td><td class="n">${m.needs_review}</td><td class="n">${rateText(m.rates.inclusion)}</td>
            <td class="n">${rateText(m.rates.recommendation)}</td><td class="n">${rateText(m.rates.negative)}</td><td class="n">${rateText(m.rates.entity_confusion)}</td>
            <td class="n">${fmtIdx(m.visibility_index.point)}</td></tr>`).join("")).join("")}</tbody></table></div></div>
  `);
  hydrateIcons($("#view")); animateBars();
}

// ---------------------------------------------------------------- responses
const RFILTERS = [
  ["all", "All", () => true], ["mentioned", "Mentioned", (r) => r.mentioned === 1], ["recommended", "Recommended", (r) => r.recommended === 1],
  ["negative", "Negative", (r) => r.negative === 1], ["confusion", "Confused", (r) => r.entity_confusion === 1],
  ["review", "Needs review / failed", (r) => r.status !== "ok"],
];
async function viewResponses() {
  setHeader("Responses", "Loading…"); loading();
  await loadAnalyses();
  if (!S.analysisId) return noAnalysis();
  const a = await getAnalysis(S.analysisId, true);
  setHeader("Responses", "Every archived answer with its labels, evidence and citations", analysisPicker());
  bindPicker();
  const st = ss.get("kvis_rfilter", { f: "all", q: "", e: "", s: "" });
  setView(`<div class="card">
    <div class="toolbar">
      <div class="chips" id="chips">${RFILTERS.map(([k, l, fn]) => `<button class="chip ${st.f === k ? "on" : ""}" data-f="${k}">${l}<span class="count">${a.results.filter(fn).length}</span></button>`).join("")}</div>
    </div>
    <div class="toolbar">
      <div class="search"><i data-icon="search"></i><input id="q" placeholder="Search prompt, competitor or ID" value="${esc(st.q)}"></div>
      <select id="fe"><option value="">All engines</option>${ENGINE_ORDER.map((e) => `<option value="${e}" ${st.e === e ? "selected" : ""}>${ENGINES[e]}</option>`).join("")}</select>
      <select id="fs"><option value="">Branded + unbranded</option><option value="1" ${st.s === "1" ? "selected" : ""}>Branded</option><option value="0" ${st.s === "0" ? "selected" : ""}>Unbranded</option></select>
      <span class="spacer"></span><span class="muted small" id="rcount"></span>
    </div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Prompt</th><th>Engine</th><th>Status</th><th>Labels</th><th class="n">Position</th><th>Competitors named</th><th class="n">Score</th></tr></thead>
      <tbody id="rbody"></tbody></table></div></div>`);
  const draw = () => {
    const f = RFILTERS.find((x) => x[0] === st.f)[2];
    const q = st.q.toLowerCase();
    const rows = a.results.filter((r) => f(r) && (!st.e || r.engine === st.e) && (st.s === "" || String(r.is_branded) === st.s)
      && (!q || [r.prompt_text, r.prompt_id, r.response_id, ...(r.competitors || [])].join(" ").toLowerCase().includes(q)));
    $("#rcount").textContent = `${rows.length} of ${a.results.length}`;
    $("#rbody").innerHTML = rows.length ? rows.map((r) => {
      const lbl = [];
      if (r.status === "failed" || r.status === "skipped") lbl.push(`<span class="tag">${esc(r.failure_code || r.status)}</span>`);
      else {
        lbl.push(r.mentioned ? '<span class="badge info">Mentioned</span>' : '<span class="badge outline">Absent</span>');
        if (r.recommended) lbl.push('<span class="badge good">Recommended</span>');
        if (r.negative) lbl.push(`<span class="badge crit" data-tip="${esc((r.negative_types || []).join(", "))}">Negative</span>`);
        if (r.entity_confusion) lbl.push(`<span class="badge warn" data-tip="Describes ${esc(r.confused_with || "another product")} as if it were Kasparro">Confused</span>`);
      }
      return `<tr class="click" data-rid="${esc(r.response_id)}">
        <td><div class="cell-main clip">${esc(r.prompt_text)}</div><div class="cell-sub">#${esc(r.prompt_id.split(":").pop())} · ${r.is_branded ? "branded" : "unbranded"} · ${esc(fmtCat(r.category))}</div></td>
        <td>${engineDot(r.engine)}</td><td>${statusBadge(r.status)}</td><td><div class="lbls">${lbl.join("")}</div></td>
        <td class="n">${r.kasparro_position != null ? `${r.kasparro_position} of ${r.list_size}` : '<span class="faint">–</span>'}</td>
        <td><div class="lbls">${(r.competitors || []).slice(0, 3).map((c) => `<span class="tag">${esc(c)}</span>`).join("")}${(r.competitors || []).length > 3 ? `<span class="faint small">+${r.competitors.length - 3}</span>` : ""}</div></td>
        <td class="n">${r.score != null ? Math.round(r.score * 100) : '<span class="faint">–</span>'}</td></tr>`;
    }).join("") : `<tr><td colspan="7"><div class="empty">${icon("search")}<h3>No responses match</h3><p>Try another filter.</p></div></td></tr>`;
    $$("#rbody tr.click").forEach((tr) => tr.onclick = () => openResponse(tr.dataset.rid));
  };
  const save = () => ss.set("kvis_rfilter", st);
  $$("#chips .chip").forEach((c) => c.onclick = () => { st.f = c.dataset.f; $$("#chips .chip").forEach((x) => x.classList.toggle("on", x === c)); save(); draw(); });
  $("#q").oninput = (ev) => { st.q = ev.target.value; save(); draw(); };
  $("#fe").onchange = (ev) => { st.e = ev.target.value; save(); draw(); };
  $("#fs").onchange = (ev) => { st.s = ev.target.value; save(); draw(); };
  draw();
}

function highlight(text, spans) {
  // model quotes as stored; mentions highlighted on the brand word itself (rule windows are ±60-char context)
  const brand = [...text.matchAll(/\bkasparro\b/gi)].map((m) => ({ label: "mentioned", origin: "rule", verified: 1, char_start: m.index, char_end: m.index + m[0].length }));
  const ok = [...spans.filter((s) => s.origin !== "rule"), ...brand].filter((s) => s.verified && s.char_start != null && s.char_end > s.char_start)
    .sort((x, y) => x.char_start - y.char_start || (x.label === "mentioned") - (y.label === "mentioned"));
  let out = "", pos = 0;
  for (const s of ok) {
    if (s.char_start < pos) continue;
    out += esc(text.slice(pos, s.char_start)) + `<mark class="ev ev-${esc(s.label)}" title="${esc(s.label)} (${esc(s.origin)})">${esc(text.slice(s.char_start, s.char_end))}</mark>`;
    pos = s.char_end;
  }
  return out + esc(text.slice(pos));
}

async function openResponse(rid) {
  openDrawer(`<div class="drawer-head"><div><h2>Loading…</h2></div><span class="spacer"></span><button class="icon-btn" data-close>${icon("x")}</button></div>
    <div class="drawer-body"><div class="skel" style="height:120px"></div><div class="skel" style="height:300px"></div></div>`);
  try {
    const d = await api(`/analyses/${S.analysisId}/responses/${rid}`);
    const r = d.result, resp = d.response;
    const yes = (v) => (v == null ? '<span class="faint">–</span>' : v ? "Yes" : "No");
    const reasons = r.review_reasons || [];
    const llmEv = d.evidence.filter((e) => e.origin === "llm");
    openDrawer(`
      <div class="drawer-head"><div style="min-width:0">
        <div class="row" style="gap:8px;margin-bottom:6px">${engineDot(resp.engine)}${statusBadge(r.status)}<span class="badge outline">${r.is_branded ? "branded" : "unbranded"}</span><span class="badge outline">${esc(fmtCat(r.category))}</span></div>
        <h2>${esc(r.prompt_text)}</h2><div class="faint small mono">${esc(resp.response_id)}</div></div>
        <span class="spacer"></span><button class="icon-btn" data-close aria-label="Close">${icon("x")}</button></div>
      <div class="drawer-body">
        ${r.status === "failed" || r.status === "skipped" ? `<div class="notice warn">${icon("alert")}<div><b>${esc(r.failure_code)}</b>: ${esc(r.failure_detail || "")}. Excluded from scores; never counted as absent.</div></div>` : ""}
        ${reasons.length ? `<div class="notice warn">${icon("alert")}<div><b>Sent to human review:</b> ${reasons.map((x) => `<code>${esc(x)}</code>`).join(" ")}</div></div>` : ""}
        <div><h3>Labels</h3><div class="label-grid">
          <div class="label-box"><span>Mentioned</span><strong>${yes(r.mentioned)}</strong></div>
          <div class="label-box"><span>Recommended</span><strong>${yes(r.recommended)}</strong></div>
          <div class="label-box"><span>Negative</span><strong>${yes(r.negative)}</strong>${(r.negative_types || []).length ? `<div class="faint small">${esc(r.negative_types.join(", "))}</div>` : ""}</div>
          <div class="label-box"><span>Entity confusion</span><strong>${yes(r.entity_confusion)}</strong>${r.confused_with ? `<div class="faint small">${esc(r.confused_with)}</div>` : ""}</div>
          <div class="label-box"><span>Position</span><strong>${r.kasparro_position != null ? `${r.kasparro_position} of ${r.list_size}` : "–"}</strong><div class="faint small">${esc(r.position_basis || "")}</div></div>
          <div class="label-box"><span>Score</span><strong>${r.score != null ? Math.round(r.score * 100) + " / 100" : "–"}</strong><div class="faint small">decided by ${esc(r.decided_by || "–")}</div></div>
        </div></div>
        ${llmEv.length ? `<div><h3>Model evidence</h3><div class="ev-list">${llmEv.map((e) => `<div><div class="quote-meta"><span class="badge ${e.label === "negative" ? "crit" : e.label === "recommended" ? "good" : e.label === "entity_confusion" ? "warn" : "info"}">${esc(e.label)}</span>${e.verified ? `<span class="badge good">${icon("check")}found in answer</span>` : '<span class="badge crit">not found verbatim</span>'}</div><div class="quote">${esc(e.quote)}</div></div>`).join("")}</div></div>` : ""}
        <div><div class="row" style="margin-bottom:8px"><h3 style="margin:0">Archived answer</h3><span class="spacer"></span>
          <span class="legend"><span><mark class="ev ev-mentioned">mention</mark></span><span><mark class="ev ev-recommended">recommend</mark></span><span><mark class="ev ev-negative">negative</mark></span><span><mark class="ev ev-entity_confusion">confusion</mark></span></span></div>
          <div class="answer">${highlight(resp.answer_text, d.evidence)}</div></div>
        ${(r.competitors || []).length ? `<div><h3>Competitors named</h3><div class="lbls">${r.competitors.map((c) => `<span class="tag">${esc(c)}</span>`).join("")}</div></div>` : ""}
        <div><h3>Citations (${d.citations.length}) · ${esc(d.citation_support)}</h3>
          ${d.citations.length ? d.citations.slice(0, 60).map((c) => `<div class="cit"><span class="faint num">${c.ord}</span>
            <a class="url" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer" title="${esc(c.url)}">${esc(c.title || c.url)}</a>
            <span class="lbls">${c.is_owned ? '<span class="badge info">kasparro.com</span>' : ""}${c.is_lookalike ? '<span class="badge warn">lookalike</span>' : ""}${c.url_mentions_brand ? '<span class="badge outline">about Kasparro</span>' : ""}<span class="tag">${esc(c.citation_type === "sources_panel" ? "panel" : "inline")}</span></span></div>`).join("") : '<p class="muted">No citations returned.</p>'}</div>
        <div><h3>Model calls</h3>${d.llm_calls.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>#</th><th>Mode</th><th>Model</th><th>Outcome</th><th class="n">Latency</th><th class="n">Tokens in/out</th></tr></thead><tbody>
          ${d.llm_calls.map((c) => `<tr><td>${c.attempt}</td><td><span class="badge outline">${esc(c.mode)}</span></td><td class="small">${esc(c.model_id)}</td><td>${c.outcome === "ok" ? '<span class="badge good">ok</span>' : `<span class="badge crit">${esc(c.outcome)}</span>`}</td><td class="n">${c.latency_ms ?? "–"} ms</td><td class="n">${c.input_tokens ?? "–"} / ${c.output_tokens ?? "–"}</td></tr>`).join("")}
          </tbody></table></div>` : '<p class="muted">Decided by deterministic rules; no model call needed.</p>'}</div>
        <div><h3>Capture metadata</h3><dl class="kv small">
          <dt>Model version</dt><dd>${esc(resp.model_version)}</dd><dt>Provider timestamp</dt><dd>${esc(resp.provider_timestamp || "not recorded")}</dd>
          <dt>Capture route</dt><dd class="mono">${esc(resp.capture_route || "–")}</dd>
          <dt>force_web_search</dt><dd>${resp.settings?.force_web_search == null ? "not recorded (null is unknown, not false)" : esc(resp.settings.force_web_search)}</dd>
          <dt>Provider payload</dt><dd>${d.provider_payload_archived ? "archived" : "not supplied"}</dd></dl></div>
      </div>`);
  } catch (e) { closeDrawer(); toastErr(e, "Could not open response"); }
}

function openDrawer(html) {
  const d = $("#drawer");
  d.innerHTML = html; $("#scrim").hidden = false;
  requestAnimationFrame(() => d.classList.add("open"));
  d.setAttribute("aria-hidden", "false");
  $$("[data-close]", d).forEach((b) => b.onclick = closeDrawer);
}
function closeDrawer() { const d = $("#drawer"); d.classList.remove("open"); d.setAttribute("aria-hidden", "true"); if ($("#modal").hidden) $("#scrim").hidden = true; }
$("#scrim").onclick = () => { closeDrawer(); closeModal(); };
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { closeModal(); closeDrawer(); } });

// ---------------------------------------------------------------- modal
function openModal(html) { const m = $("#modal"); m.innerHTML = `<div class="modal-card">${html}</div>`; m.hidden = false; $("#scrim").hidden = false; $$("[data-close]", m).forEach((b) => b.onclick = closeModal); }
function closeModal() { $("#modal").hidden = true; $("#modal").innerHTML = ""; if (!$("#drawer").classList.contains("open")) $("#scrim").hidden = true; }

// ---------------------------------------------------------------- reports
async function viewReports() {
  setHeader("Reports & review", "Draft → submitted → approved/rejected · only approved versions export"); loading();
  const [reports] = await Promise.all([api("/reports"), loadAnalyses()]);
  const byId = Object.fromEntries((S.analyses || []).map((a) => [a.analysis_id, a]));
  const isAnalyst = S.me.role === "analyst";
  setHeader("Reports & review", "Draft → submitted → approved/rejected · only approved versions export",
    isAnalyst ? `<button class="btn primary" id="newReport">${icon("plus")}New report</button>` : "");
  setView(`
    <div class="notice info">${icon("info")}<div>${isAnalyst
      ? "You are the <b>analyst</b>: create a report from an analysis, edit it, and submit it for review. Submitting freezes that version."
      : "You are the <b>reviewer</b>: open a report and approve or reject the version that is in review, with a comment."}</div></div>
    <div class="card section">${reports.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>Report</th><th>Analysis</th><th class="n">Latest version</th><th>State</th><th>Created</th><th></th></tr></thead><tbody>
      ${reports.map((r) => { const a = byId[r.analysis_id]; return `<tr class="click" data-id="${esc(r.report_id)}">
        <td><div class="cell-main mono">${esc(r.report_id)}</div><div class="cell-sub">by ${esc(r.created_by)}</div></td>
        <td>${a ? `${modeBadge(a.llm_mode, ["replay", "local", "live"].includes(a.llm_mode))}` : esc(r.analysis_id)}</td>
        <td class="n">v${r.version_no}</td><td>${stateBadge(r.state)}</td><td class="muted">${esc(ago(r.created_at))}</td>
        <td class="n"><span class="faint">${icon("arrow")}</span></td></tr>`; }).join("")}</tbody></table></div>`
      : `<div class="empty">${icon("file")}<h3>No reports yet</h3><p>${isAnalyst ? "Create one from a finished analysis." : "The analyst has not created a report yet."}</p>${isAnalyst ? '<button class="btn primary" id="newReport2">New report</button>' : ""}</div>`}</div>`);
  $$("tr[data-id]").forEach((tr) => tr.onclick = () => { location.hash = `#/reports/${tr.dataset.id}`; });
  $$("tr[data-id] svg").forEach((s) => { s.style.width = "16px"; });
  [$("#newReport"), $("#newReport2")].forEach((b) => b && (b.onclick = newReportModal));
}

function newReportModal() {
  const done = (S.analyses || []).filter((a) => a.status !== "partial");
  openModal(`<div class="modal-head"><h2>New report</h2><span class="spacer"></span><button class="icon-btn" data-close>${icon("x")}</button></div>
    <div class="modal-body"><p class="muted">The report is generated from the analysis: scores, three evidence-backed diagnostics and three prioritised remedies. You can edit the wording before submitting.</p>
      <label class="field"><span>Analysis</span><select id="nrA">${done.map((a) => `<option value="${esc(a.analysis_id)}" ${a.analysis_id === S.analysisId ? "selected" : ""}>${esc(prettyModel(a))} — ${esc(MODE_DESC[a.llm_mode] || a.llm_mode)} — ${esc(when(a.started_at))}</option>`).join("")}</select></label></div>
    <div class="modal-foot"><button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="nrGo">${icon("plus")}Create report</button></div>`);
  $("#nrGo").onclick = async () => {
    $("#nrGo").disabled = true;
    try { const r = await api("/reports", { method: "POST", body: JSON.stringify({ analysis_id: $("#nrA").value }) }); closeModal(); toast("good", "Report created", "Version 1 is a draft."); location.hash = `#/reports/${r.report_id}`; }
    catch (e) { $("#nrGo").disabled = false; toastErr(e); }
  };
}

let RPT = null;
async function viewReport(id, versionNo) {
  setHeader("Report", "Loading…"); if (!RPT || RPT.report_id !== id) loading();
  const r = await api(`/reports/${id}${versionNo ? `?version_no=${versionNo}` : ""}`);
  RPT = r;
  const c = r.content, shown = r.versions.find((v) => v.version_no === r.shown_version_no), latest = r.versions[r.versions.length - 1];
  const isAnalyst = S.me.role === "analyst";
  setHeader(c.title || "Report", `${r.report_id} · v${shown.version_no} of ${r.versions.length}`, `<a class="btn sm ghost" href="#/reports">${icon("back")}All reports</a>`);
  const segs = c.scores?.by_segment || {};
  const actions = [];
  if (isAnalyst) {
    actions.push(`<button class="btn" id="aEdit">${icon("edit")}${latest.state === "draft" ? "Edit draft" : "Edit (creates new draft)"}</button>`);
    if (latest.state === "draft") actions.push(`<button class="btn primary" id="aSubmit">${icon("send")}Submit v${latest.version_no} for review</button>`);
  }
  const reviewBox = !isAnalyst && shown.state === "submitted" ? `
    <div class="card card-pad section" style="border-color:var(--warn)"><div class="stack">
      <div class="row"><span class="badge warn"><span class="dot warn"></span>Awaiting your decision</span><span class="muted small">Version ${shown.version_no} · submitted by ${esc(shown.submitted_by)} ${esc(ago(shown.submitted_at))} · content hash <span class="mono">${esc(shown.content_sha256.slice(0, 12))}</span></span></div>
      <label class="field"><span>Comment (required, saved with your decision)</span><textarea id="rvComment" rows="3" placeholder="What did you check? What needs changing?"></textarea></label>
      <div class="row"><button class="btn good" id="rvApprove">${icon("check")}Approve v${shown.version_no}</button><button class="btn danger" id="rvReject">${icon("x")}Reject v${shown.version_no}</button>
        <span class="muted small">Approval authorises export of exactly this version.</span></div></div></div>` : "";
  const dec = shown.decision;
  setView(`
    <div class="card card-pad">
      <div class="row" style="align-items:flex-start;gap:16px">
        <div style="min-width:0;flex:1"><div class="row" style="gap:8px;margin-bottom:8px">${stateBadge(shown.state)}${shown.stale ? '<span class="badge outline" data-tip="A newer version exists; this approval covers only this version">superseded</span>' : ""}${!shown.is_latest ? '<span class="badge outline">older version</span>' : ""}</div>
          <h2 style="font-size:20px">${esc(c.title)}</h2>
          ${c.summary ? `<p class="muted" style="margin-top:6px;max-width:80ch">${esc(c.summary)}</p>` : ""}</div>
        <div class="row">${actions.join("")}
          <button class="btn" id="aExport" data-tip="Exports the latest version, only if it is approved and unchanged">${icon("download")}Export latest</button>
          ${shown.state === "approved" && !shown.is_latest ? `<button class="btn" id="aExportShown">${icon("download")}Export v${shown.version_no}</button>` : ""}</div>
      </div>
      <div class="section"><h3 class="small faint" style="text-transform:uppercase;letter-spacing:.06em;margin-bottom:10px">Versions</h3>
        <div class="timeline">${r.versions.map((v) => `<div class="tl-item"><button class="tl-node ${v.state} ${v.version_no === shown.version_no ? "current" : ""}" data-v="${v.version_no}" aria-label="Show version ${v.version_no}">${v.version_no}</button>
          <div class="tl-body"><strong>${esc(STATE_BADGE[v.state][1])}</strong><span class="faint">${v.decision ? `${esc(v.decision.decision)} by ${esc(v.decision.reviewer)}` : v.submitted_by ? `submitted by ${esc(v.submitted_by)}` : `by ${esc(v.created_by)}`} · ${esc(ago(v.decision?.decided_at || v.submitted_at || v.updated_at))}</span></div></div>`).join("")}</div></div>
      ${dec ? `<div class="notice ${dec.decision === "approved" ? "good" : "warn"} section">${icon(dec.decision === "approved" ? "check" : "alert")}<div><b>${esc(dec.decision === "approved" ? "Approved" : "Rejected")}</b> by ${esc(dec.reviewer)} · ${esc(ago(dec.decided_at))}<div>“${esc(dec.comment)}”</div></div></div>` : ""}
    </div>
    ${reviewBox}
    <div class="notice section">${icon("info")}<div class="small">${esc(c.meta?.caveat || "")} ${modeBadge(c.meta?.execution_mode, c.meta?.model_quality_verified)}</div></div>
    <div class="grid kpis section">${["branded", "unbranded"].map((s) => { const m = segs[s]; if (!m) return ""; return `
      <div class="card tile"><span class="tile-label">${s === "branded" ? "Named in question · included" : "Discovery · included"}</span><span class="tile-value">${rateText(m.rates.inclusion)}</span>${meter(m.rates.inclusion)}<span class="tile-sub">${m.valid} valid · ${m.needs_review} review · ${m.failed} failed</span></div>
      <div class="card tile"><span class="tile-label">${s === "branded" ? "Named · recommended" : "Discovery · recommended"}</span><span class="tile-value">${rateText(m.rates.recommendation)}</span>${meter(m.rates.recommendation)}<span class="tile-sub">index ${m.visibility_index.point ?? "n/a"}</span></div>`; }).join("")}</div>
    <div class="section-title"><h2>Diagnostics</h2><span class="muted small">recorded pattern · possible explanation · how to test it</span></div>
    <div class="grid">${(c.diagnostics || []).map(diagCard).join("")}</div>
    <div class="section-title"><h2>Prioritised remedies</h2><span class="muted small">proposals only; nothing is executed</span></div>
    <div class="grid three">${(c.remedies || []).map(remedyCard).join("")}</div>
    ${c.notes ? `<div class="card card-pad section"><h3 style="font-size:14px;margin-bottom:6px">Notes</h3><p class="muted" style="white-space:pre-wrap">${esc(c.notes)}</p></div>` : ""}
    <div class="card card-pad section"><h3 style="font-size:14px;margin-bottom:8px">Reviewer checklist</h3>
      <div class="ev-list">${(c.reviewer_checklist || []).map((x) => `<div class="row small" style="flex-wrap:nowrap;align-items:flex-start"><span class="dot info" style="margin-top:7px"></span><span>${esc(x)}</span></div>`).join("")}</div></div>`);
  animateBars();
  $$(".tl-node").forEach((b) => b.onclick = () => viewReport(id, Number(b.dataset.v)));
  $$("[data-rid]").forEach((b) => b.onclick = () => { S.analysisId = r.analysis_id; openResponse(b.dataset.rid); });
  const act = async (fn, okTitle, okMsg) => { try { await fn(); toast("good", okTitle, okMsg); await viewReport(id); } catch (e) { toastErr(e); } };
  if ($("#aSubmit")) $("#aSubmit").onclick = () => act(() => api(`/reports/${id}/submit`, { method: "POST" }), "Submitted for review", "This version is now frozen.");
  if ($("#aEdit")) $("#aEdit").onclick = () => editModal(id);
  if ($("#rvApprove")) $("#rvApprove").onclick = () => decide("approved");
  if ($("#rvReject")) $("#rvReject").onclick = () => decide("rejected");
  async function decide(decision) {
    const comment = $("#rvComment").value.trim();
    if (!comment) { $("#rvComment").focus(); return toast("crit", "Comment required", "Explain your decision before approving or rejecting."); }
    act(() => api(`/reports/${id}/decision`, { method: "POST", body: JSON.stringify({ version_no: shown.version_no, decision, comment }) }),
      decision === "approved" ? "Version approved" : "Version rejected", decision === "approved" ? "It can now be exported." : "Export is blocked; the analyst can revise it.");
  }
  $("#aExport").onclick = () => exportReport(id, null);
  if ($("#aExportShown")) $("#aExportShown").onclick = () => exportReport(id, shown.version_no);
}

function diagCard(d) {
  return `<div class="card diag"><div class="diag-head"><span class="diag-id ${d.kind === "win" ? "win" : ""}">${esc(d.id)}</span>
    <div style="min-width:0"><h3>${esc(d.title)}</h3><div class="faint small">${esc(d.kind)} · ${esc(d.affected)} responses affected</div></div></div>
    <dl class="kv"><dt>Recorded pattern</dt><dd>${esc(d.pattern)}</dd><dt>Possible explanation</dt><dd>${esc(d.hypothesis)}</dd><dt>How to test it</dt><dd>${esc(d.test)}</dd></dl>
    <div class="ev-list">${(d.evidence || []).map((e) => `<div><div class="quote-meta">${engineDot(e.engine)}<span>#${esc(String(e.prompt_id || "").split(":").pop())}</span>
      <button class="btn sm ghost" data-rid="${esc(e.response_id)}">${icon("link")}<span class="mono">${esc(e.response_id.slice(0, 8))}</span></button>
      ${Object.entries(e.claims || {}).filter(([k]) => !["citation_url"].includes(k)).map(([k, v]) => `<span class="tag">${esc(k)}: ${esc(Array.isArray(v) ? v.join(", ") : v)}</span>`).join("")}
      ${e.char_start != null ? `<span class="faint">chars ${e.char_start}–${e.char_end}</span>` : ""}</div>
      <div class="quote">${e.char_start != null ? "…" : ""}${esc(e.excerpt.trim())}${e.char_start != null ? "…" : ""}</div></div>`).join("")}</div></div>`;
}
function remedyCard(r) {
  return `<div class="card diag"><div class="diag-head"><span class="diag-id">${esc(r.id)}</span><div><h3>${esc(r.title)}</h3>
    <div class="faint small">priority ${esc(r.priority)} · follows from ${esc((r.diagnostic_ids || []).join(", "))}</div></div></div>
    <dl class="kv stacked"><dt>Problem</dt><dd>${esc(r.problem)}</dd><dt>Action</dt><dd>${esc(r.action)}</dd><dt>Expected benefit</dt><dd>${esc(r.expected_benefit)}</dd>
      <dt>Effort</dt><dd>${esc(r.effort)}</dd><dt>Uncertainty</dt><dd>${esc(r.uncertainty)}</dd><dt>Validation</dt><dd>${esc(r.validation)}</dd></dl></div>`;
}

async function editModal(reportId) {
  // always edit on top of the LATEST version (the server applies the patch to the latest content)
  let r;
  try { r = await api(`/reports/${reportId}`); } catch (e) { return toastErr(e); }
  const latest = r.versions[r.versions.length - 1];
  const c = r.content;
  const forks = latest.state !== "draft";
  const ta = (id, label, v, rows = 3) => `<label class="field"><span>${label}</span><textarea id="${id}" rows="${rows}">${esc(v)}</textarea></label>`;
  const inp = (id, label, v) => `<label class="field"><span>${label}</span><input id="${id}" value="${esc(v)}"></label>`;
  openModal(`<div class="modal-head"><h2>Edit report</h2><span class="spacer"></span><button class="icon-btn" data-close>${icon("x")}</button></div>
    <div class="modal-body">
      ${forks ? `<div class="notice warn">${icon("alert")}<div>Version ${latest.version_no} is <b>${esc(latest.state)}</b>. Saving creates <b>version ${latest.version_no + 1}</b> as a new draft that needs its own review. Version ${latest.version_no} stays unchanged.</div></div>` : ""}
      ${inp("eTitle", "Title", c.title)}${ta("eSummary", "Executive summary", c.summary, 3)}
      ${(c.diagnostics || []).map((d, i) => `<fieldset class="group"><legend>${esc(d.id)} · diagnostic</legend>
        ${inp(`d${i}title`, "Title", d.title)}${ta(`d${i}pattern`, "Recorded pattern", d.pattern)}${ta(`d${i}hyp`, "Possible explanation", d.hypothesis, 2)}${ta(`d${i}test`, "How to test it", d.test, 2)}
        <p class="faint small">${(d.evidence || []).length} evidence items are kept as generated and cannot be edited here.</p></fieldset>`).join("")}
      ${(c.remedies || []).map((m, i) => `<fieldset class="group"><legend>${esc(m.id)} · remedy</legend>
        ${inp(`r${i}title`, "Title", m.title)}${ta(`r${i}action`, "Action", m.action)}${ta(`r${i}benefit`, "Expected benefit", m.expected_benefit, 2)}
        <div class="grid two" style="gap:12px">${inp(`r${i}effort`, "Effort", m.effort)}${inp(`r${i}unc`, "Uncertainty", m.uncertainty)}</div>${ta(`r${i}val`, "Validation step", m.validation, 2)}</fieldset>`).join("")}
      ${ta("eNotes", "Notes", c.notes, 3)}
    </div>
    <div class="modal-foot"><button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="eSave">${icon("check")}${forks ? `Save as v${latest.version_no + 1}` : "Save draft"}</button></div>`);
  $("#eSave").onclick = async () => {
    const v = (id) => $("#" + id).value;
    const diagnostics = (c.diagnostics || []).map((d, i) => ({ ...d, title: v(`d${i}title`), pattern: v(`d${i}pattern`), hypothesis: v(`d${i}hyp`), test: v(`d${i}test`) }));
    const remedies = (c.remedies || []).map((m, i) => ({ ...m, title: v(`r${i}title`), action: v(`r${i}action`), expected_benefit: v(`r${i}benefit`), effort: v(`r${i}effort`), uncertainty: v(`r${i}unc`), validation: v(`r${i}val`) }));
    $("#eSave").disabled = true;
    try {
      const res = await api(`/reports/${r.report_id}`, { method: "PATCH", body: JSON.stringify({ title: v("eTitle"), summary: v("eSummary"), notes: v("eNotes"), diagnostics, remedies }) });
      closeModal();
      toast("good", res.edit_effect === "edited_in_place" ? "Draft saved" : `Saved as version ${res.latest_version_no}`, res.edit_effect === "edited_in_place" ? "" : "The new draft needs its own review before export.");
      viewReport(r.report_id);
    } catch (e) { $("#eSave").disabled = false; toastErr(e, "Could not save"); }
  };
}

async function exportReport(id, versionNo) {
  try {
    const r = await api(`/reports/${id}/export${versionNo ? `?version_no=${versionNo}` : ""}`);
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${r.report_id}-v${r.version_no}.json` });
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
    toast("good", `Exported version ${r.version_no}`, r.superseded ? "This is an older approved version; a newer version exists." : `Approved by ${r.approval.reviewer}.`);
  } catch (e) {
    const help = { EXPORT_NOT_APPROVED: "Only an approved version can be exported.", EXPORT_REJECTED: "The reviewer rejected this version.", EXPORT_STALE: "The report was edited after approval; the new version needs review." };
    toast("crit", "Export refused", help[e.code] || e.message, `${e.status} ${e.code}`);
  }
}

// ---------------------------------------------------------------- data
async function viewData() {
  setHeader("Data", "Archived inputs and analysis runs"); loading();
  const [datasets] = await Promise.all([api("/datasets"), loadAnalyses(true)]);
  const health = await api("/health", { noAuth: true });
  const isAnalyst = S.me.role === "analyst";
  setView(`
    <div class="grid kpis">
      <div class="card tile"><span class="tile-label">Database</span><span class="tile-value" style="font-size:20px">${esc(health.db_kind)}</span><span class="tile-sub">status ${esc(health.db)}</span></div>
      <div class="card tile"><span class="tile-label">Default model mode</span><span class="tile-value" style="font-size:20px">${esc(health.default_mode)}</span><span class="tile-sub">${health.replay_records} recorded real-model outputs</span></div>
      <div class="card tile"><span class="tile-label">Datasets</span><span class="tile-value">${datasets.length}</span><span class="tile-sub">identical re-imports are reused</span></div>
      <div class="card tile"><span class="tile-label">Analyses</span><span class="tile-value">${S.analyses.length}</span><span class="tile-sub">versions ${esc(health.versions.rules)} · ${esc(health.versions.scoring)}</span></div>
    </div>
    <div class="grid two section">
      <div class="card"><div class="card-head"><div><h2>Import dataset</h2><p class="muted">Validated against the input contract; bad records are listed, valid ones kept</p></div></div>
        <div class="card-pad stack">${isAnalyst ? `
          <div class="row"><button class="btn" id="impPack">${icon("database")}Import server pack</button><span class="muted small">uses the pack deployed with the server</span></div>
          <div class="drop" id="drop" tabindex="0">${icon("upload")}<div><strong>Drop the pack's JSONL files here</strong> or click to choose</div><div class="small faint">prompts.jsonl · responses.jsonl · citations.jsonl</div>
            <input type="file" id="files" multiple accept=".jsonl" hidden><div class="file-list" id="fileList"></div></div>
          <button class="btn primary" id="impUp" disabled>${icon("upload")}Upload &amp; import</button>
          <pre id="impOut" class="small muted" style="white-space:pre-wrap;margin:0" hidden></pre>` : `<p class="muted">Only the analyst can import data.</p>`}</div></div>
      <div class="card"><div class="card-head"><div><h2>Run analysis</h2><p class="muted">Runs in time-budgeted batches and resumes until every response has a result</p></div></div>
        <div class="card-pad stack">${isAnalyst ? `
          <label class="field"><span>Dataset</span><select id="runDs">${datasets.map((d) => `<option value="${esc(d.dataset_id)}">${esc(d.dataset_id)} · ${esc(ago(d.imported_at))}</option>`).join("") || "<option value=''>Import a dataset first</option>"}</select></label>
          <label class="field"><span>Model mode</span><select id="runMode">
            <option value="replay" ${health.modes.replay ? "" : "disabled"}>replay · recorded real-model outputs (no model needed)</option>
            <option value="stub">stub · keyless heuristic (mechanics only)</option>
            <option value="local">local · Ollama (needs a reachable server)</option>
            <option value="live" ${health.modes.live ? "" : "disabled"}>live · hosted API (approved key only)</option></select></label>
          <button class="btn primary" id="runGo" ${datasets.length ? "" : "disabled"}>${icon("play")}Run analysis</button>
          <div id="runProg" hidden><div class="row small"><span id="runTxt">Starting…</span><span class="spacer"></span><span id="runPct" class="num"></span></div><div class="meter" style="margin-top:6px"><span id="runBar"></span></div></div>` : `<p class="muted">Only the analyst can run analyses.</p>`}</div></div>
    </div>
    <div class="card section"><div class="card-head"><h2>Analyses</h2></div>
      <div class="table-wrap"><table class="t"><thead><tr><th>Analysis</th><th>Mode</th><th>Status</th><th>Started by</th><th>Started</th><th></th></tr></thead><tbody>
      ${S.analyses.map((a) => `<tr><td class="mono">${esc(a.analysis_id)}</td><td>${modeBadge(a.llm_mode, ["replay", "local", "live"].includes(a.llm_mode))}</td>
        <td>${a.status === "completed" ? '<span class="badge good"><span class="dot ok"></span>completed</span>' : a.status === "partial" ? '<span class="badge info">partial</span>' : `<span class="badge warn">${esc(a.status.replace(/_/g, " "))}</span>`}</td>
        <td>${esc(a.started_by)}</td><td class="muted">${esc(ago(a.started_at))}</td>
        <td class="n"><button class="btn sm ghost" data-use="${esc(a.analysis_id)}">${a.analysis_id === S.analysisId ? "Selected" : "Use"}</button></td></tr>`).join("") || '<tr><td colspan="6" class="muted">No analyses yet.</td></tr>'}</tbody></table></div></div>
    <div class="card section"><div class="card-head"><h2>Datasets</h2></div>
      <div class="table-wrap"><table class="t"><thead><tr><th>Dataset</th><th>Run</th><th>Source</th><th>Imported by</th><th>Imported</th></tr></thead><tbody>
      ${datasets.map((d) => `<tr><td class="mono">${esc(d.dataset_id)}</td><td class="mono small">${esc(d.run_id)}</td><td>${esc(d.source)}</td><td>${esc(d.imported_by)}</td><td class="muted">${esc(ago(d.imported_at))}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">No datasets yet.</td></tr>'}</tbody></table></div></div>`);
  $$("[data-use]").forEach((b) => b.onclick = () => { S.analysisId = b.dataset.use; ss.set("kvis_analysis", S.analysisId); toast("info", "Analysis selected", "Overview and Responses now show it."); viewData(); });
  if (!isAnalyst) return;
  const show = (obj) => { $("#impOut").hidden = false; $("#impOut").textContent = JSON.stringify(obj, null, 2); };
  const afterImport = (res) => { toast("good", res.reused ? "Dataset already imported" : "Dataset imported", res.reused ? "Identical content: the existing dataset was reused." : `${res.counts.responses_new} responses, ${res.counts.citations_new} citations, ${res.counts.rejected} rejected.`); show({ dataset_id: res.dataset_id, reused: res.reused, counts: res.counts, rejected: res.rejected_records.slice(0, 5) }); };
  $("#impPack").onclick = async () => { try { afterImport(await api("/datasets", { method: "POST", body: JSON.stringify({ source: "pack" }) })); viewData(); } catch (e) { toastErr(e, "Import failed"); } };
  const picked = {};
  const take = (files) => {
    for (const f of files) { const k = ["prompts", "responses", "citations"].find((x) => f.name.toLowerCase().includes(x)); if (k) picked[k] = f; }
    $("#fileList").innerHTML = Object.entries(picked).map(([k, f]) => `<div class="row small"><span class="badge good">${icon("check")}${k}</span><span class="muted">${esc(f.name)} · ${(f.size / 1024).toFixed(0)} KB</span></div>`).join("");
    $("#impUp").disabled = !picked.responses;
  };
  const drop = $("#drop");
  drop.onclick = () => $("#files").click();
  drop.onkeydown = (ev) => { if (ev.key === "Enter" || ev.key === " ") $("#files").click(); };
  $("#files").onchange = (ev) => take(ev.target.files);
  drop.ondragover = (ev) => { ev.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (ev) => { ev.preventDefault(); drop.classList.remove("over"); take(ev.dataTransfer.files); };
  const parse = async (f) => f ? (await f.text()).split(/\r?\n/).filter((l) => l.trim()).map((l, i) => { try { return JSON.parse(l); } catch { return { __malformed_line: i + 1 }; } }) : [];
  $("#impUp").onclick = async () => {
    $("#impUp").disabled = true;
    try {
      const [prompts, responses, citations] = await Promise.all([parse(picked.prompts), parse(picked.responses), parse(picked.citations)]);
      afterImport(await api("/datasets", { method: "POST", body: JSON.stringify({ source: "upload", prompts, responses, citations }) })); viewData();
    } catch (e) { toastErr(e, "Import failed"); $("#impUp").disabled = false; }
  };
  $("#runGo").onclick = async () => {
    const body = { dataset_id: $("#runDs").value, mode: $("#runMode").value };
    $("#runGo").disabled = true; $("#runProg").hidden = false;
    const prog = (a) => { const done = a.counts.eligible - a.counts.pending; const p = a.counts.eligible ? (100 * done) / a.counts.eligible : 0;
      $("#runTxt").textContent = `${done} of ${a.counts.eligible} responses processed`; $("#runPct").textContent = `${Math.round(p)}%`; $("#runBar").style.width = p + "%"; };
    try {
      let a = await api("/analyses", { method: "POST", body: JSON.stringify(body) }); prog(a);
      while (a.status === "partial") { a = await api(`/analyses/${a.analysis_id}/continue`, { method: "POST" }); prog(a); }
      S.analysisId = a.analysis_id; ss.set("kvis_analysis", a.analysis_id); S.cache = {};
      toast(a.counts.failed ? "info" : "good", `Analysis ${a.status.replace(/_/g, " ")}`, `${a.counts.ok} ok · ${a.counts.needs_review} needs review · ${a.counts.failed} failed`);
      location.hash = "#/overview";
    } catch (e) { toastErr(e, "Analysis could not start"); $("#runGo").disabled = false; }
  };
}

// ---------------------------------------------------------------- activity
async function viewActivity() {
  setHeader("Activity", "Every action and every refusal, from the server's audit log"); loading();
  const rows = await api("/audit?limit=300");
  const outcome = (o) => o.startsWith("denied") ? `<span class="badge crit"><span class="dot crit"></span>${esc(o.replace("denied:", "denied · "))}</span>`
    : ["approved", "exported", "created", "submitted", "ok"].some((x) => o.startsWith(x)) ? `<span class="badge good"><span class="dot ok"></span>${esc(o)}</span>`
    : o === "rejected" ? `<span class="badge warn"><span class="dot warn"></span>rejected</span>` : `<span class="badge">${esc(o.replace(/_/g, " "))}</span>`;
  setView(`<div class="card">${rows.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Outcome</th></tr></thead><tbody>
    ${rows.map((r) => `<tr><td class="muted" title="${esc(r.at)}">${esc(ago(r.at))}</td>
      <td>${esc(r.actor || "–")} ${r.role ? `<span class="role-badge ${esc(r.role)}">${esc(r.role)}</span>` : ""}</td>
      <td class="mono small">${esc(r.action)}</td><td class="mono small">${esc(r.target || "–")}</td><td>${outcome(r.outcome)}</td></tr>`).join("")}
    </tbody></table></div>` : `<div class="empty">${icon("activity")}<h3>No activity yet</h3></div>`}</div>`);
}

// ---------------------------------------------------------------- boot
(async function boot() {
  hydrateIcons(); paintThemeButtons(); paintCredits();
  if (readLinkTokens() || S.token) {
    try { S.demo = (await api("/auth/demo", { noAuth: true })).accounts || []; } catch { S.demo = []; }
    return useToken(S.token);
  }
  showLogin();
})();
