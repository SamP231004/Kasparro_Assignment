// Kasparro Visibility Review UI: a thin client over /api. All permissions are enforced server-side.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let TOKEN = "";
try { TOKEN = sessionStorage.getItem("kvis_token") || ""; } catch { /* storage may be blocked */ }
// Sign-in links: https://<site>/#analyst=<t>&reviewer=<t> (or #token=<t>). The fragment is never sent to the
// server or logged; it is read once, kept for this tab only, and removed from the address bar. The labels in
// the link are only for the Switch button: the role shown and enforced always comes from the server (/me).
const ROLE_TOKENS = {};
try { Object.assign(ROLE_TOKENS, JSON.parse(sessionStorage.getItem("kvis_tokens") || "{}")); } catch { /* ignore */ }
function readLinkTokens() {
  const p = new URLSearchParams(location.hash.slice(1));
  if (!p.has("token") && !p.has("analyst") && !p.has("reviewer")) return false;
  for (const role of ["analyst", "reviewer"]) if (p.get(role)) ROLE_TOKENS[role] = p.get(role);
  TOKEN = p.get("token") || p.get("analyst") || p.get("reviewer");
  try { sessionStorage.setItem("kvis_token", TOKEN); sessionStorage.setItem("kvis_tokens", JSON.stringify(ROLE_TOKENS)); } catch { /* ignore */ }
  history.replaceState(null, "", location.pathname + location.search);
  return true;
}
readLinkTokens();
window.addEventListener("hashchange", async () => {
  if (readLinkTokens()) { await whoami(); refreshAll(); loadAnalyses(); loadReports(); }
});
let currentAnalysis = null, currentReport = null, shownVersion = null;

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (TOKEN) headers.Authorization = "Bearer " + TOKEN;
  const res = await fetch("/api" + path, { ...opts, headers });
  let body = null;
  try { body = await res.json(); } catch { body = { error: { code: "NON_JSON", message: res.statusText } }; }
  if (!res.ok) { const e = new Error(body?.error?.message || res.statusText); e.status = res.status; e.body = body; throw e; }
  return body;
}
const show = (el, obj) => { $(el).textContent = typeof obj === "string" ? obj : JSON.stringify(obj, null, 2); };
const showErr = (el, e) => show(el, `HTTP ${e.status ?? "?"}: ${JSON.stringify(e.body ?? e.message, null, 2)}`);

// ---------- tabs & auth
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "analysis") loadAnalyses();
  if (b.dataset.tab === "report") loadReports();
  if (b.dataset.tab === "audit") loadAudit();
}));
$("auth").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  TOKEN = $("token").value.trim();
  try { sessionStorage.setItem("kvis_token", TOKEN); } catch { /* ignore */ }
  await whoami(); refreshAll(); loadAnalyses(); loadReports();
});
async function whoami() {
  try {
    const me = await api("/me");
    $("who").textContent = `${me.actor} · ${me.role}`;
    $("signin").hidden = true;
    $("token").value = "";
    ROLE_TOKENS[me.role] = TOKEN;
    try { sessionStorage.setItem("kvis_tokens", JSON.stringify(ROLE_TOKENS)); } catch { /* ignore */ }
    const other = me.role === "analyst" ? "reviewer" : "analyst";
    $("switchRole").hidden = !ROLE_TOKENS[other];
    $("switchRole").textContent = `Switch to ${other}`;
    $("switchRole").dataset.role = other;
    return true;
  } catch {
    $("who").textContent = TOKEN ? "invalid token" : "not signed in";
    $("signin").hidden = false;
    $("switchRole").hidden = true;
    return false;
  }
}
$("switchRole").onclick = async () => {
  TOKEN = ROLE_TOKENS[$("switchRole").dataset.role];
  try { sessionStorage.setItem("kvis_token", TOKEN); } catch { /* ignore */ }
  await whoami(); refreshAll(); loadAnalyses(); loadReports();
  if (currentReport) openReport(currentReport.report_id, shownVersion);
};
$("signOut").onclick = () => {
  TOKEN = ""; for (const k of Object.keys(ROLE_TOKENS)) delete ROLE_TOKENS[k];
  try { sessionStorage.removeItem("kvis_token"); sessionStorage.removeItem("kvis_tokens"); } catch { /* ignore */ }
  location.reload();
};

// ---------- data
async function loadHealth() { try { show("health", await api("/health")); } catch (e) { showErr("health", e); } }
async function loadDatasets() {
  if (!TOKEN) { $("datasets").innerHTML = "<p class='muted'>Sign in to see datasets.</p>"; return; }
  try {
    const ds = await api("/datasets");
    $("datasets").innerHTML = ds.length ? table(["dataset_id", "run_id", "source", "imported_by", "imported_at"], ds) : "<p class='muted'>none yet</p>";
    $("dsSelect").innerHTML = ds.map((d) => `<option>${esc(d.dataset_id)}</option>`).join("");
  } catch (e) { $("datasets").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}
$("importPack").onclick = async () => {
  show("importOut", "importing…");
  try { show("importOut", await api("/datasets", { method: "POST", body: JSON.stringify({ source: "pack" }) })); loadDatasets(); }
  catch (e) { showErr("importOut", e); }
};
async function readJsonl(input) {
  const f = input.files[0];
  if (!f) return null;
  const lines = (await f.text()).split(/\r?\n/).filter((l) => l.trim());
  return lines.map((l, i) => { try { return JSON.parse(l); } catch { return { __malformed_line: i + 1 }; } });
}
$("importUpload").onclick = async () => {
  try {
    const [prompts, responses, citations] = await Promise.all([readJsonl($("fPrompts")), readJsonl($("fResponses")), readJsonl($("fCitations"))]);
    if (!responses) return show("importOut", "choose at least responses.jsonl (and prompts.jsonl unless already imported)");
    show("importOut", "uploading…");
    show("importOut", await api("/datasets", { method: "POST", body: JSON.stringify({ source: "upload", prompts: prompts || [], responses, citations: citations || [] }) }));
    loadDatasets();
  } catch (e) { showErr("importOut", e); }
};

// ---------- analysis
async function loadAnalyses() {
  try {
    const rows = await api("/analyses");
    $("analyses").innerHTML = rows.length ? table(["analysis_id", "status", "llm_mode", "model_id", "started_by", "started_at"], rows, "analysis_id", "openAnalysis") : "<p class='muted'>none yet</p>";
  } catch (e) { $("analyses").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}
$("runAnalysis").onclick = async () => {
  const body = { dataset_id: $("dsSelect").value };
  if ($("modeSelect").value) body.mode = $("modeSelect").value;
  show("runOut", "running…");
  try {
    let a = await api("/analyses", { method: "POST", body: JSON.stringify(body) });
    while (a.status === "partial") {
      show("runOut", `partial: ${JSON.stringify(a.counts)}; continuing…`);
      a = await api(`/analyses/${a.analysis_id}/continue`, { method: "POST" });
    }
    show("runOut", { analysis_id: a.analysis_id, status: a.status, execution_mode: a.execution_mode, counts: a.counts, llm: a.llm });
    loadAnalyses(); openAnalysis(a.analysis_id);
  } catch (e) { showErr("runOut", e); }
};
window.openAnalysis = async (id) => {
  const a = await api(`/analyses/${id}?include=results`);
  currentAnalysis = a;
  $("analysisView").hidden = false;
  $("anId").textContent = id;
  const banner = a.model_quality_verified ? "" : `<div class="banner">Execution mode <b>${esc(a.execution_mode)}</b>: mechanics only; model-quality results are unverified.</div>`;
  $("anMeta").innerHTML = banner + kv({ status: a.status, mode: a.execution_mode, model: a.model_id, versions: JSON.stringify(a.versions),
    counts: JSON.stringify(a.counts), "llm calls / cost": `${a.llm.calls_made} / $${a.llm.cost_usd}`, failures: a.failures.length, "needs review": a.needs_review.length });
  renderScores(a.scores);
  renderResults();
};
function pct(r) { return r && r.n ? `${r.k}/${r.n}` : "–"; }
function renderScores(s) {
  if (!s) { $("anScores").innerHTML = "<p class='muted'>scores appear when the run completes</p>"; return; }
  const rows = Object.entries(s.by_segment_engine).map(([k, m]) => ({
    group: k, eligible: m.eligible, valid: m.valid, failed: m.failed, review: m.needs_review, coverage: m.coverage,
    inclusion: pct(m.rates.inclusion), recommended: pct(m.rates.recommendation), negative: pct(m.rates.negative),
    owned_citation: pct(m.rates.owned_citation), confusion: pct(m.rates.entity_confusion),
    index: m.visibility_index.point ?? `n/a (${m.visibility_index.reason})`,
    bounds: m.visibility_index.point == null ? "" : `${m.visibility_index.low}–${m.visibility_index.high}` }));
  for (const [k, m] of Object.entries(s.by_segment)) rows.push({ group: `<b>${k} (all engines)</b>`, eligible: m.eligible, valid: m.valid, failed: m.failed, review: m.needs_review, coverage: m.coverage,
    inclusion: pct(m.rates.inclusion), recommended: pct(m.rates.recommendation), negative: pct(m.rates.negative), owned_citation: pct(m.rates.owned_citation),
    confusion: pct(m.rates.entity_confusion), index: m.visibility_index.point ?? "n/a", bounds: "" });
  $("anScores").innerHTML = table(Object.keys(rows[0]), rows, null, null, ["group"]) + `<p class="muted small">${esc(s.formula)}. ${esc(s.denominator_rule)}.</p>`;
}
$("resFilter").onchange = renderResults;
function renderResults() {
  if (!currentAnalysis) return;
  const f = $("resFilter").value;
  const rows = currentAnalysis.results.filter((r) => !f || (f === "problem" ? r.status !== "ok" : r[f] === 1)).map((r) => ({
    response: r.response_id, prompt: r.prompt_id.split(":").pop(), engine: r.engine, branded: r.is_branded ? "yes" : "no",
    status: r.status + (r.failure_code ? ` (${r.failure_code})` : ""), M: r.mentioned ?? "–", R: r.recommended ?? "–", N: r.negative ?? "–", X: r.entity_confusion ?? "–",
    pos: r.kasparro_position ?? r.position_basis ?? "–", competitors: (r.competitors || []).slice(0, 5).join(", "),
    evidence: (r.evidence || []).filter((e) => e.origin === "llm" || e.label !== "mentioned").slice(0, 2)
      .map((e) => `${e.label}${e.verified ? "" : " (unverified)"}: “${e.quote.slice(0, 140)}”`).join(" · ") }));
  $("anResults").innerHTML = rows.length ? table(Object.keys(rows[0]), rows, "response", "openResponse", []) : "<p class='muted'>no rows</p>";
}
window.openResponse = async (rid) => {
  try { show("anDetail", await api(`/analyses/${currentAnalysis.analysis_id}/responses/${rid}`)); $("anDetail").scrollIntoView({ behavior: "smooth" }); }
  catch (e) { showErr("anDetail", e); }
};
$("mkReport").onclick = async () => {
  try { const r = await api("/reports", { method: "POST", body: JSON.stringify({ analysis_id: currentAnalysis.analysis_id }) });
    document.querySelector('[data-tab="report"]').click(); openReport(r.report_id); }
  catch (e) { alert(`HTTP ${e.status}: ${JSON.stringify(e.body)}`); }
};

// ---------- reports
async function loadReports() {
  try {
    const rows = await api("/reports");
    $("reports").innerHTML = rows.length ? table(["report_id", "analysis_id", "version_no", "state", "created_by", "created_at"], rows, "report_id", "openReport") : "<p class='muted'>none yet. Create one from an analysis.</p>";
  } catch (e) { $("reports").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}
window.openReport = async (id, versionNo) => {
  const r = await api(`/reports/${id}` + (versionNo ? `?version_no=${versionNo}` : ""));
  currentReport = r; shownVersion = r.shown_version_no;
  $("reportView").hidden = false; $("rpId").textContent = id;
  $("rpVersions").innerHTML = table(["v", "state", "hash", "created_by", "submitted_by", "decision", "comment", "stale"], r.versions.map((v) => ({
    v: v.version_no + (v.is_latest ? " (latest)" : ""), state: `<span class="state ${v.state}">${v.state}</span>`, hash: v.content_sha256.slice(0, 10),
    created_by: v.created_by, submitted_by: v.submitted_by || "", decision: v.decision ? `${v.decision.decision} by ${v.decision.reviewer}` : "",
    comment: v.decision?.comment || "", stale: v.stale ? "yes" : "" })), null, null, ["state"]);
  $("rpVersionSel").innerHTML = r.versions.map((v) => `<option value="${v.version_no}" ${v.version_no === shownVersion ? "selected" : ""}>v${v.version_no} · ${v.state}</option>`).join("");
  renderReportContent(r.content);
  $("eTitle").value = r.content.title || ""; $("eSummary").value = r.content.summary || ""; $("eNotes").value = r.content.notes || "";
  $("eDiag").value = JSON.stringify(r.content.diagnostics, null, 2); $("eRem").value = JSON.stringify(r.content.remedies, null, 2);
};
$("rpVersionSel").onchange = () => openReport(currentReport.report_id, Number($("rpVersionSel").value));
function renderReportContent(c) {
  const seg = c.scores?.by_segment || {};
  const segRows = Object.entries(seg).map(([k, m]) => ({ segment: k, eligible: m.eligible, valid: m.valid, failed: m.failed, needs_review: m.needs_review,
    inclusion: pct(m.rates.inclusion), recommended: pct(m.rates.recommendation), negative: pct(m.rates.negative), index: m.visibility_index.point ?? "n/a" }));
  const diags = (c.diagnostics || []).map((d) => `<div class="diag"><b>${esc(d.id)} · ${esc(d.title)}</b> <span class="muted">(${esc(d.kind)}, affected ${esc(d.affected)})</span>
    <p><b>Recorded pattern:</b> ${esc(d.pattern)}</p><p><b>Possible explanation:</b> ${esc(d.hypothesis)}</p><p><b>How to test:</b> ${esc(d.test)}</p>
    ${(d.evidence || []).map((e) => `<blockquote>${esc(e.engine)} · ${esc(e.prompt_id)} · <span class="mono">${esc(e.response_id)}</span> · claims ${esc(JSON.stringify(e.claims))}${e.char_start != null ? ` · chars ${e.char_start}–${e.char_end}` : ""}\n“${esc(e.excerpt)}”</blockquote>`).join("")}</div>`).join("");
  const rems = (c.remedies || []).map((r) => `<div class="diag"><b>${esc(r.id)} (priority ${esc(r.priority)}) · ${esc(r.title)}</b> <span class="muted">← ${esc((r.diagnostic_ids || []).join(", "))}</span>
    <dl class="kv"><dt>Problem</dt><dd>${esc(r.problem)}</dd><dt>Action</dt><dd>${esc(r.action)}</dd><dt>Expected benefit</dt><dd>${esc(r.expected_benefit)}</dd>
    <dt>Effort</dt><dd>${esc(r.effort)}</dd><dt>Uncertainty</dt><dd>${esc(r.uncertainty)}</dd><dt>Validation</dt><dd>${esc(r.validation)}</dd>
    <dt>Evidence</dt><dd class="mono small">${esc((r.supporting_evidence || []).join(", "))}</dd></dl></div>`).join("");
  $("rpContent").innerHTML = `<h3>${esc(c.title)}</h3>${c.summary ? `<p>${esc(c.summary)}</p>` : ""}
    <div class="banner">${esc(c.meta?.caveat)} Mode: <b>${esc(c.meta?.execution_mode)}</b>${c.meta?.model_quality_verified ? "" : " (model quality unverified)"}.</div>
    <h3>Scores (branded and unbranded never pooled)</h3>${segRows.length ? table(Object.keys(segRows[0]), segRows) : ""}
    <h3>Diagnostics</h3>${diags}<h3>Remedies</h3>${rems}${c.notes ? `<h3>Notes</h3><p>${esc(c.notes)}</p>` : ""}
    <h3>Reviewer checklist</h3><ul>${(c.reviewer_checklist || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
}
async function act(fn) {
  try { show("rpOut", await fn()); await openReport(currentReport.report_id); loadReports(); }
  catch (e) { showErr("rpOut", e); }
}
$("saveEdit").onclick = () => act(async () => {
  const patch = { title: $("eTitle").value, summary: $("eSummary").value, notes: $("eNotes").value };
  try { patch.diagnostics = JSON.parse($("eDiag").value); patch.remedies = JSON.parse($("eRem").value); }
  catch { throw Object.assign(new Error("Diagnostics/remedies must be valid JSON"), { status: "client" }); }
  const r = await api(`/reports/${currentReport.report_id}`, { method: "PATCH", body: JSON.stringify(patch) });
  return { edit_effect: r.edit_effect, latest_version_no: r.latest_version_no };
});
$("submitBtn").onclick = () => act(() => api(`/reports/${currentReport.report_id}/submit`, { method: "POST" }).then((r) => ({ submitted: r.latest_version_no })));
const decideBtn = (decision) => () => act(() => api(`/reports/${currentReport.report_id}/decision`, { method: "POST",
  body: JSON.stringify({ version_no: shownVersion, decision, comment: $("decComment").value }) }).then((r) => ({ version_no: r.shown_version_no, state: r.shown_state })));
$("approveBtn").onclick = decideBtn("approved");
$("rejectBtn").onclick = decideBtn("rejected");
async function doExport(versionNo) {
  try {
    const r = await api(`/reports/${currentReport.report_id}/export` + (versionNo ? `?version_no=${versionNo}` : ""));
    show("rpOut", { exported_version: r.version_no, superseded: r.superseded, sha256: r.content_sha256, approval: r.approval });
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${r.report_id}-v${r.version_no}.json` });
    a.click(); URL.revokeObjectURL(a.href);
  } catch (e) { showErr("rpOut", e); }
}
$("exportLatest").onclick = () => doExport(null);
$("exportShown").onclick = () => doExport(shownVersion);

// ---------- audit
async function loadAudit() {
  try { $("audit").innerHTML = table(["at", "actor", "role", "action", "target", "outcome"], await api("/audit?limit=200")); }
  catch (e) { $("audit").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}
$("loadAudit").onclick = loadAudit;

// ---------- helpers
function table(cols, rows, linkCol, linkFn, rawCols = []) {
  const head = cols.map((c) => `<th>${esc(c)}</th>`).join("");
  const body = rows.map((r) => "<tr>" + cols.map((c) => {
    const v = r[c];
    if (c === linkCol) return `<td><button class="link" onclick="${linkFn}('${esc(v)}')">${esc(v)}</button></td>`;
    const cell = rawCols.includes(c) ? (v ?? "") : esc(v ?? "");
    return `<td class="${typeof v === "number" ? "num" : ""}">${cell}</td>`;
  }).join("") + "</tr>").join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}
function kv(obj) { return `<dl class="kv">${Object.entries(obj).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`; }
function refreshAll() { loadHealth(); loadDatasets(); }
whoami(); refreshAll();
