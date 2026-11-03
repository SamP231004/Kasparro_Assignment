// Kasparro API reference: rendered from the live OpenAPI schema (/api/openapi.json).
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const P = {
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  play: '<path d="m7 4 13 8-13 8z"/>', lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  github: '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
  linkedin: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 10v7M8 7v.01M12 17v-4a2 2 0 0 1 4 0v4M12 10v7"/>',
  check: '<path d="m5 12 5 5L20 7"/>', alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
};
const icon = (n) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${P[n] || ""}</svg>`;
const AUTHOR = { name: "Samarth Patel", portfolio: "https://samp231004.github.io/Portfolio/",
  github: "https://github.com/SamP231004", linkedin: "https://www.linkedin.com/in/samp231004/" };
const TAG_INFO = {
  auth: ["Authentication", "Exchange credentials for a bearer token, or list the demo accounts."],
  system: ["System", "Health, the caller's identity and the audit log."],
  datasets: ["Datasets", "Import and validate the archived prompts, answers and citations."],
  analyses: ["Analyses", "Classify every response, score it and inspect the evidence."],
  reports: ["Reports & review", "Draft, submit, approve or reject, and export reports."],
};
const EXAMPLES = {
  "post /auth/login": { username: "analyst", password: "your-password" },
  "post /datasets": { source: "pack" },
  "post /analyses": { dataset_id: "ds_…", mode: "replay" },
  "post /reports": { analysis_id: "an_…" },
  "patch /reports/{report_id}": { summary: "Kasparro is absent from every discovery answer…" },
  "post /reports/{report_id}/decision": { version_no: 1, decision: "approved", comment: "Evidence checked against the response IDs." },
};
const BASE = location.origin + "/api";
let TOKEN = "";
try { TOKEN = JSON.parse(sessionStorage.getItem("kvis_token") || '""') || ""; } catch { TOKEN = ""; }

// ---------- theme (same circular reveal as the app)
const theme = () => document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
const paintTheme = () => $$('[data-action="theme"]').forEach((b) => { b.innerHTML = icon(theme() === "dark" ? "sun" : "moon"); });
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest('[data-action="theme"]'); if (!btn) return;
  const next = theme() === "dark" ? "light" : "dark";
  const apply = () => { document.documentElement.dataset.theme = next; try { localStorage.setItem("kvis_theme", next); } catch { /* ignore */ } paintTheme(); };
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return apply();
  const r = btn.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document.startViewTransition(apply).ready.then(() => document.documentElement.animate(
    { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
    { duration: 620, easing: "cubic-bezier(0.2, 0.7, 0.2, 1)", pseudoElement: "::view-transition-new(root)" }));
});
function toast(kind, title, msg = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `<span class="t-icon">${icon(kind === "good" ? "check" : "alert")}</span><div><strong>${esc(title)}</strong>${msg ? `<div class="muted">${esc(msg)}</div>` : ""}</div>`;
  $("#toasts").appendChild(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 260); }, 2600);
}
document.addEventListener("mouseover", (ev) => { const t = ev.target.closest("[data-tip]"); const tip = $("#tip"); if (!t) { tip.hidden = true; return; } tip.textContent = t.dataset.tip; tip.hidden = false; });
document.addEventListener("mousemove", (ev) => { const tip = $("#tip"); if (tip.hidden) return; tip.style.left = Math.min(ev.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = ev.clientY + 16 + "px"; });

// ---------- schema helpers
let SPEC = null;
const ref = (s) => (s && s.$ref ? SPEC.components.schemas[s.$ref.split("/").pop()] : s);
function typeOf(s) {
  s = ref(s) || {};
  if (s.anyOf) return s.anyOf.map(typeOf).filter((t) => t !== "null").join(" | ") + (s.anyOf.some((x) => x.type === "null") ? " | null" : "");
  if (s.enum) return s.enum.map((v) => JSON.stringify(v)).join(" | ");
  if (s.const !== undefined) return JSON.stringify(s.const);
  if (s.type === "array") return `${typeOf(s.items)}[]`;
  return s.type || (s.properties ? "object" : "any");
}
function constraints(s) {
  s = ref(s) || {};
  const inner = s.anyOf ? s.anyOf.find((x) => x.type !== "null") || {} : s;
  const c = [];
  for (const [k, l] of [["minLength", "min length"], ["maxLength", "max length"], ["minimum", "≥"], ["maximum", "≤"], ["minItems", "min items"], ["maxItems", "max items"], ["pattern", "pattern"]]) {
    if (inner[k] !== undefined) c.push(`${l} ${inner[k]}`);
  }
  if (s.default !== undefined && s.default !== null) c.push(`default ${JSON.stringify(s.default)}`);
  return c.join(" · ");
}
function fieldsTable(schema) {
  const s = ref(schema);
  if (!s?.properties) return "";
  const req = new Set(s.required || []);
  return `<table class="t docs-table"><thead><tr><th>Field</th><th>Type</th><th>Notes</th></tr></thead><tbody>${Object.entries(s.properties).map(([name, p]) => `
    <tr><td><code>${esc(name)}</code>${req.has(name) ? ' <span class="req">required</span>' : ""}</td><td><code class="type">${esc(typeOf(p))}</code></td>
      <td class="muted small">${esc(constraints(p))}</td></tr>`).join("")}</tbody></table>
    <p class="faint small" style="margin-top:6px">Unknown fields are rejected with 422, including any attempt to send a <code>role</code> or <code>actor</code>.</p>`;
}
const slug = (m, p) => `${m}-${p}`.replace(/[^a-z0-9]+/gi, "-").replace(/-+$/, "").toLowerCase();

// ---------- render
function curl(method, path, op, body) {
  const auth = (op["x-roles"] || []).length ? ` \\\n  -H "Authorization: Bearer $TOKEN"` : "";
  const data = body ? ` \\\n  -H "Content-Type: application/json" \\\n  -d '${JSON.stringify(body)}'` : "";
  return `curl -X ${method.toUpperCase()} "${BASE}${path}"${auth}${data}`;
}
function endpoint(path, method, op) {
  const roles = op["x-roles"] || [];
  const params = (op.parameters || []).filter((p) => !(p.in === "header" && p.name.toLowerCase() === "authorization"));
  const bodySchema = op.requestBody?.content?.["application/json"]?.schema;
  const example = EXAMPLES[`${method} ${path}`] || (bodySchema ? {} : null);
  const codes = Object.keys(op.responses || {});
  const extra = (op.description || "").match(/\b(4\d\d)\b/g) || [];
  const allCodes = [...new Set([...codes, ...(roles.length ? ["401", "403"] : []), ...extra])].sort();
  const id = slug(method, path);
  return `<section class="card endpoint" id="${id}">
    <div class="ep-head"><span class="method ${method}">${method.toUpperCase()}</span><code class="ep-path">${esc(path)}</code>
      <span class="spacer"></span>${roles.length ? roles.map((r) => `<span class="role-badge ${r}">${icon("lock")}${esc(r)}</span>`).join("") : '<span class="badge outline">public</span>'}</div>
    <h3>${esc(op.summary || "")}</h3>
    <p class="muted">${esc(op.description || "")}</p>
    ${params.length ? `<h4>Parameters</h4><table class="t docs-table"><thead><tr><th>Name</th><th>In</th><th>Type</th><th>Notes</th></tr></thead><tbody>
      ${params.map((p) => `<tr><td><code>${esc(p.name)}</code>${p.required ? ' <span class="req">required</span>' : ""}</td><td>${esc(p.in)}</td><td><code class="type">${esc(typeOf(p.schema))}</code></td><td class="muted small">${esc(constraints(p.schema))}</td></tr>`).join("")}
      </tbody></table>` : ""}
    ${bodySchema ? `<h4>Request body</h4>${fieldsTable(bodySchema)}` : ""}
    <h4>Responses</h4><div class="codes">${allCodes.map((c) => `<span class="code-pill c${c[0]}">${esc(c)}</span>`).join("")}</div>
    <h4>Example</h4><div class="codeblock"><button class="icon-btn copy" data-copy aria-label="Copy">${icon("copy")}</button><pre>${esc(curl(method, path, op, example))}</pre></div>
    <details class="try"><summary>${icon("play")}Try it</summary>
      <div class="try-body" data-method="${method}" data-path="${esc(path)}">
        ${params.map((p) => `<label class="field"><span>${esc(p.name)} <span class="faint">(${esc(p.in)})</span></span><input data-param="${esc(p.name)}" data-in="${esc(p.in)}" placeholder="${esc(typeOf(p.schema))}"></label>`).join("")}
        ${bodySchema ? `<label class="field"><span>JSON body</span><textarea data-body rows="5" spellcheck="false">${esc(JSON.stringify(example || {}, null, 2))}</textarea></label>` : ""}
        <div class="row"><button class="btn primary sm" data-send>${icon("play")}Send request</button><span class="muted small">${roles.length ? (TOKEN ? "Uses the token from your signed-in app session." : "Sign in to the app in this browser first, or paste a token above.") : "No token needed."}</span></div>
        <div class="try-out" hidden><div class="row small"><span class="code-pill" data-status></span><span class="faint" data-time></span></div><pre data-out></pre></div>
      </div></details>
  </section>`;
}

async function render() {
  try { SPEC = await (await fetch("/api/openapi.json")).json(); }
  catch { $("#docsMain").innerHTML = `<div class="card empty">${icon("alert")}<h3>Could not load the API schema</h3></div>`; return; }
  const groups = {};
  for (const [path, ops] of Object.entries(SPEC.paths)) for (const [method, op] of Object.entries(ops)) {
    const tag = (op.tags || ["other"])[0]; (groups[tag] = groups[tag] || []).push([path, method, op]);
  }
  const order = ["auth", "system", "datasets", "analyses", "reports", ...Object.keys(groups).filter((t) => !TAG_INFO[t])];
  $("#docsNav").innerHTML = `<a href="#introduction" class="nav-top">Introduction</a><a href="#authentication" class="nav-top">Authentication &amp; roles</a><a href="#errors" class="nav-top">Errors</a>
    ${order.filter((t) => groups[t]).map((t) => `<div class="nav-group">${esc((TAG_INFO[t] || [t])[0])}</div>${groups[t].map(([p, m, op]) =>
      `<a href="#${slug(m, p)}"><span class="method sm ${m}">${m.toUpperCase()}</span><span>${esc(op.summary || p)}</span></a>`).join("")}`).join("")}
    <div class="credit" data-credit></div>`;
  $("#docsMain").innerHTML = `
    <section id="introduction" class="docs-intro">
      <span class="badge info">REST · JSON · OpenAPI ${esc(SPEC.openapi)}</span>
      <h1>${esc(SPEC.info.title)}</h1>
      <p class="lede">Import archived AI answers, classify how they represent Kasparro, score visibility with explicit denominators, and run a human review that controls what can be exported.</p>
      <div class="grid three" style="margin-top:18px">
        <div class="card card-pad"><div class="faint small">Base URL</div><code class="mono">${esc(BASE)}</code></div>
        <div class="card card-pad"><div class="faint small">Authentication</div><div>Bearer token per role</div></div>
        <div class="card card-pad"><div class="faint small">Typical flow</div><div>import → analyse → report → submit → decide → export</div></div>
      </div>
    </section>
    <section id="authentication" class="card card-pad docs-section">
      <h2>Authentication &amp; roles</h2>
      <p class="muted">Send <code>Authorization: Bearer &lt;token&gt;</code>. Tokens and their roles are configured on the server; a role or actor sent by the caller is never trusted. Get a token with <a href="#${slug("post", "/auth/login")}">POST /auth/login</a>.</p>
      <table class="t docs-table" style="margin-top:12px"><thead><tr><th>Role</th><th>Can do</th><th>Cannot do</th></tr></thead><tbody>
        <tr><td><span class="role-badge analyst">analyst</span></td><td>Import data, run analyses, create/edit reports, submit, export</td><td>Approve or reject</td></tr>
        <tr><td><span class="role-badge reviewer">reviewer</span></td><td>Approve or reject a submitted version (comment required), export</td><td>Import, analyse, edit, submit</td></tr>
      </tbody></table>
      <div class="row" style="margin-top:14px"><input id="tokIn" type="password" placeholder="Paste a bearer token for “Try it”" style="flex:1;min-width:220px" autocomplete="off">
        <button class="btn sm" id="tokSet">Use token</button><span class="small" id="tokState"></span></div>
    </section>
    <section id="errors" class="card card-pad docs-section">
      <h2>Errors</h2>
      <p class="muted">Every error has the same shape:</p>
      <div class="codeblock"><pre>{ "error": { "code": "EXPORT_STALE", "message": "Latest v3 is draft; the approval of v2 does not cover later edits", "details": { … } } }</pre></div>
      <table class="t docs-table" style="margin-top:12px"><thead><tr><th>Status</th><th>Meaning</th><th>Example codes</th></tr></thead><tbody>
        <tr><td><span class="code-pill c4">401</span></td><td>Missing or unknown token / wrong credentials</td><td><code>UNAUTHENTICATED</code> <code>INVALID_CREDENTIALS</code></td></tr>
        <tr><td><span class="code-pill c4">403</span></td><td>Valid token, wrong role</td><td><code>FORBIDDEN_ROLE</code> <code>SELF_REVIEW</code></td></tr>
        <tr><td><span class="code-pill c4">404</span></td><td>Unknown resource</td><td><code>REPORT_NOT_FOUND</code></td></tr>
        <tr><td><span class="code-pill c4">409</span></td><td>State conflict</td><td><code>INVALID_STATE</code> <code>EXPORT_NOT_APPROVED</code> <code>EXPORT_REJECTED</code> <code>EXPORT_STALE</code> <code>INTEGRITY_ERROR</code> <code>MODE_NOT_CONFIGURED</code></td></tr>
        <tr><td><span class="code-pill c4">422</span></td><td>Validation failed</td><td><code>INVALID_REQUEST</code> <code>NO_VALID_RECORDS</code> <code>UNKNOWN_EVIDENCE</code></td></tr>
      </tbody></table>
    </section>
    ${order.filter((t) => groups[t]).map((t) => `<div class="docs-group"><h2>${esc((TAG_INFO[t] || [t])[0])}</h2><p class="muted">${esc((TAG_INFO[t] || ["", ""])[1])}</p></div>
      ${groups[t].map(([p, m, op]) => endpoint(p, m, op)).join("")}`).join("")}
    <footer class="docs-foot credit" data-credit></footer>`;
  $$("[data-credit]").forEach((el) => {
    el.innerHTML = `<span>Built by <a href="${AUTHOR.portfolio}" target="_blank" rel="noopener">${AUTHOR.name}</a></span><span class="socials">
      <a href="${AUTHOR.portfolio}" target="_blank" rel="noopener" aria-label="Portfolio" data-tip="Portfolio">${icon("globe")}</a>
      <a href="${AUTHOR.github}" target="_blank" rel="noopener" aria-label="GitHub" data-tip="GitHub">${icon("github")}</a>
      <a href="${AUTHOR.linkedin}" target="_blank" rel="noopener" aria-label="LinkedIn" data-tip="LinkedIn">${icon("linkedin")}</a></span>`;
  });
  bind();
  spy();
}

async function showIdentity() {
  const el = $("#tokState");
  if (!TOKEN) { el.innerHTML = '<span class="faint">Not signed in: public endpoints only.</span>'; return; }
  try {
    const r = await fetch(BASE + "/me", { headers: { Authorization: "Bearer " + TOKEN } });
    const me = r.ok ? await r.json() : null;
    el.innerHTML = me ? `<span class="badge good">${icon("check")}${esc(me.actor)} · ${esc(me.role)}</span>` : '<span class="badge crit">token not recognised</span>';
  } catch { el.textContent = ""; }
}

function bind() {
  $("#tokSet").onclick = () => {
    TOKEN = $("#tokIn").value.trim(); $("#tokIn").value = "";
    try { sessionStorage.setItem("kvis_token", JSON.stringify(TOKEN)); } catch { /* ignore */ }
    showIdentity();
  };
  showIdentity();
  $$("[data-copy]").forEach((b) => b.onclick = async () => {
    try { await navigator.clipboard.writeText(b.nextElementSibling.textContent); toast("good", "Copied"); } catch { toast("crit", "Copy failed"); }
  });
  $$("[data-send]").forEach((b) => b.onclick = async () => {
    const box = b.closest(".try-body");
    let path = box.dataset.path; const q = new URLSearchParams();
    for (const inp of $$("[data-param]", box)) {
      if (!inp.value) continue;
      if (inp.dataset.in === "path") path = path.replace(`{${inp.dataset.param}}`, encodeURIComponent(inp.value)); else q.set(inp.dataset.param, inp.value);
    }
    const opts = { method: box.dataset.method.toUpperCase(), headers: { "Content-Type": "application/json" } };
    if (TOKEN) opts.headers.Authorization = "Bearer " + TOKEN;
    const bodyEl = $("[data-body]", box);
    if (bodyEl) { try { opts.body = JSON.stringify(JSON.parse(bodyEl.value || "{}")); } catch { return toast("crit", "Body is not valid JSON"); } }
    const t0 = performance.now(); b.disabled = true;
    try {
      const res = await fetch(BASE + path + (q.toString() ? `?${q}` : ""), opts);
      const txt = await res.text(); let out = txt;
      try { out = JSON.stringify(JSON.parse(txt), null, 2); } catch { /* not JSON */ }
      const o = $(".try-out", box); o.hidden = false;
      const st = $("[data-status]", o); st.textContent = res.status; st.className = `code-pill c${String(res.status)[0]}`;
      $("[data-time]", o).textContent = `${Math.round(performance.now() - t0)} ms`;
      $("[data-out]", o).textContent = out.length > 20000 ? out.slice(0, 20000) + "\n… (truncated in this view)" : out;
    } catch (e) { toast("crit", "Request failed", e.message); } finally { b.disabled = false; }
  });
  $("#docsMenu").innerHTML = icon("menu");
  $("#docsMenu").onclick = () => $("#docsNav").classList.toggle("open");
  $$("#docsNav a").forEach((a) => a.addEventListener("click", () => $("#docsNav").classList.remove("open")));
}

function spy() {
  const links = new Map($$('#docsNav a[href^="#"]').map((a) => [a.getAttribute("href").slice(1), a]));
  const obs = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) {
      $$("#docsNav a.active").forEach((x) => x.classList.remove("active"));
      const a = links.get(e.target.id); if (a) { a.classList.add("active"); a.scrollIntoView({ block: "nearest" }); }
    }
  }, { rootMargin: "-20% 0px -70% 0px" });
  $$("section[id]").forEach((s) => obs.observe(s));
}

paintTheme();
render();
