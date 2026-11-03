"""Build a draft report from a finished analysis: scores, three diagnostics, three prioritised remedies.

Diagnostics are computed from stored labels and citations, never written free-hand. Each evidence item
carries the response ID, the label value it relies on ("claims") and an exact excerpt with character
offsets, so eval/grader.py can check the claim against the database. The analyst can edit wording
afterwards; edits are validated and re-reviewed.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from .db import DB, now_iso
from .pipeline import get_analysis, result_rows

CAPTURE_CAVEAT = ("Snapshot of one historical run captured 31 Jul 2026 (India, English, via DataForSEO): "
                  "one answer per prompt and engine. It does not establish a persistent ranking or prove a fix.")


def _excerpt(text: str, start: int, end: int, pad: int = 90) -> tuple[str, int, int]:
    s, e = max(0, start - pad), min(len(text), end + pad)
    return text[s:e], s, e


def _texts(db: DB, ids: list[str]) -> dict[str, str]:
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    return {r["response_id"]: r["answer_text"] for r in
            db.all(f"SELECT response_id, answer_text FROM responses WHERE response_id IN ({marks})", ids)}


def _spans(db: DB, analysis_id: str, label: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in db.all("SELECT * FROM evidence_spans WHERE analysis_id = ? AND label = ? AND verified = 1 "
                    "ORDER BY origin DESC, char_start", (analysis_id, label)):
        out.setdefault(s["response_id"], s)
    return out


def _pick(rows: list[dict], k: int = 3) -> list[dict]:
    """One per engine first (spread), then fill."""
    seen, out = set(), []
    for r in rows:
        if r["engine"] not in seen:
            out.append(r); seen.add(r["engine"])
    for r in rows:
        if len(out) >= k:
            break
        if r not in out:
            out.append(r)
    return out[:k]


def _ev(r: dict, claims: dict, excerpt: str, s: int | None, e: int | None) -> dict:
    return {"response_id": r["response_id"], "prompt_id": r["prompt_id"], "engine": r["engine"],
            "claims": claims, "excerpt": excerpt, "char_start": s, "char_end": e, "source_field": "answer_text"}


ENGINE_NAMES = {"aimode": "Google AI Mode", "chatgpt": "ChatGPT", "gemini": "Gemini"}


def _listing(pairs) -> str:
    """Readable 'a 3, b 2' text for report prose (never a raw dict repr)."""
    return ", ".join(f"{ENGINE_NAMES.get(str(k), str(k).replace('_', ' '))} {v}" for k, v in pairs) or "none"


def _rate_str(k: int, n: int) -> str:
    return f"{k}/{n}" + (f" ({100 * k / n:.0f}%)" if n else "")


def build_diagnostics(db: DB, analysis_id: str) -> tuple[list[dict], dict]:
    rows = result_rows(db, analysis_id)
    valid = [r for r in rows if r["status"] == "ok"]
    texts = _texts(db, [r["response_id"] for r in rows])
    cands: list[dict] = []

    # --- discovery gap (unbranded inclusion)
    ub = [r for r in valid if not r["is_branded"]]
    ub_in = [r for r in ub if r["mentioned"]]
    by_eng = {e: _rate_str(sum(1 for r in ub if r["engine"] == e and r["mentioned"]),
                           sum(1 for r in ub if r["engine"] == e)) for e in ("aimode", "chatgpt", "gemini")}
    comp = Counter(c for r in ub for c in r["competitors"])
    absent = sorted([r for r in ub if not r["mentioned"] and r["competitors"]],
                    key=lambda r: (r["category"] != "tool_discovery", -len(r["competitors"]), r["prompt_id"]))
    ev = []
    for r in _pick(absent):
        t = texts[r["response_id"]]
        first = r["competitors"][0]
        i = t.find(first)
        exc, s, e = _excerpt(t, i, i + len(first)) if i >= 0 else (t[:180], 0, min(180, len(t)))
        ev.append(_ev(r, {"mentioned": 0, "competitor_named": first}, exc, s, e))
    if ub:
        loss = len(ub) - len(ub_in)
        cands.append({
            "key": "discovery_gap", "kind": "loss", "affected": loss,
            "title": "Kasparro is missing from unbranded discovery answers",
            "pattern": (f"Kasparro is named in {_rate_str(len(ub_in), len(ub))} valid answers to prompts that do "
                        f"not name it (by engine: {_listing(by_eng.items())}). Most-named alternatives in the same answers: "
                        f"{_listing(comp.most_common(6))}."),
            "hypothesis": ("Answers to category questions draw on third-party comparison content; a brand with "
                           "little independent coverage is less likely to be retrieved. Not established by this data."),
            "test": ("Rank the domains cited by unbranded answers and check whether any page on them mentions "
                     "Kasparro; repeat the 25 unbranded prompts on several days to separate noise from absence."),
            "evidence": ev})

    # --- entity confusion
    conf = [r for r in valid if r["entity_confusion"]]
    spans = _spans(db, analysis_id, "entity_confusion")
    ev = []
    for r in _pick(conf):
        t = texts[r["response_id"]]
        sp = spans.get(r["response_id"])
        if sp and sp["char_start"] is not None:
            exc, s, e = _excerpt(t, sp["char_start"], sp["char_end"], 40)
        else:
            sig = json.loads(r["rule_signals_json"] or "{}")
            hit = next((h for h in sig.get("lookalike_hits", []) if h[0] >= 0), None)
            exc, s, e = _excerpt(t, hit[0], hit[1]) if hit else (t[:180], 0, min(180, len(t)))
        ev.append(_ev(r, {"entity_confusion": 1, "mentioned": r["mentioned"]}, exc, s, e))
    br = [r for r in valid if r["is_branded"]]
    conf_eng = Counter(r["engine"] for r in conf)
    look_cit = db.all("SELECT c.domain, COUNT(*) AS n FROM citations c JOIN response_results rr ON "
                      "rr.response_id = c.response_id WHERE rr.analysis_id = ? AND c.is_lookalike = 1 "
                      "GROUP BY c.domain ORDER BY n DESC", (analysis_id,))
    if conf or look_cit:
        cands.append({
            "key": "entity_confusion", "kind": "loss", "affected": len(conf),
            "title": "Engines substitute a different product for Kasparro",
            "pattern": (f"{len(conf)} of {len(br)} valid branded answers describe another product as if it were "
                        f"Kasparro (by engine: {_listing(conf_eng.items())}). Lookalike-domain citations: "
                        f"{_listing((d['domain'], d['n']) for d in look_cit[:6])}."),
            "hypothesis": ("Name similarity to established products (e.g. Kaspr) plus thin entity signals. The "
                           "archived homepage schema (reference/brand_snapshot.json) has no sameAs links."),
            "test": "Compare confusion rate per engine on the 25 branded prompts across repeated captures.",
            "evidence": ev})

    # --- negative characterisation in branded answers
    neg = [r for r in valid if r["negative"]]
    nspans = _spans(db, analysis_id, "negative")
    neg_sorted = sorted(neg, key=lambda r: ("competitor_preferred" not in r["negative_types"], r["prompt_id"]))
    ev = []
    for r in _pick([r for r in neg_sorted if r["response_id"] in nspans]):
        sp = nspans[r["response_id"]]
        t = texts[r["response_id"]]
        exc, s, e = _excerpt(t, sp["char_start"], sp["char_end"], 20)
        ev.append(_ev(r, {"negative": 1, "negative_types": r["negative_types"]}, exc, s, e))
    types = Counter(t for r in neg for t in r["negative_types"])
    cats = Counter(r["category"] for r in neg)
    if neg:
        cands.append({
            "key": "negative_characterisation", "kind": "loss", "affected": len(neg),
            "title": "Branded answers carry unfavourable characterisations",
            "pattern": (f"{_rate_str(len(neg), len(br))} valid branded answers characterise Kasparro negatively "
                        f"(types: {_listing(types.most_common())}; categories: {_listing(cats.most_common(4))})."),
            "hypothesis": ("Some criticism may be accurate: Kasparro's own site centres on D2C/commerce while several "
                           "prompts ask about B2B SaaS. Other criticism reflects the absence of independent reviews."),
            "test": ("Split negatives by type; compare capability_gap claims with Kasparro's dated public pages and "
                     "trust_or_evidence_doubt claims with whether independent reviews exist."),
            "evidence": ev})

    # --- third-party evidence base (citations whose URL is about Kasparro)
    tp = db.all("SELECT c.domain, COUNT(*) AS n, COUNT(DISTINCT c.response_id) AS responses FROM citations c "
                "JOIN response_results rr ON rr.response_id = c.response_id WHERE rr.analysis_id = ? AND "
                "(c.url_mentions_brand = 1 OR c.is_owned = 1) GROUP BY c.domain ORDER BY n DESC", (analysis_id,))
    if tp:
        own = sum(d["n"] for d in tp if d["domain"] == "kasparro.com")
        ex = db.all("SELECT c.citation_id, c.response_id, c.url FROM citations c JOIN response_results rr ON "
                    "rr.response_id = c.response_id WHERE rr.analysis_id = ? AND c.url_mentions_brand = 1 "
                    "ORDER BY c.citation_id", (analysis_id,))
        rmap = {r["response_id"]: r for r in rows}
        ev, seen_dom = [], set()
        for c in ex:
            dom = c["url"].split("/")[2]
            if dom in seen_dom or c["response_id"] not in rmap:
                continue
            seen_dom.add(dom)
            r = rmap[c["response_id"]]
            ev.append(_ev(r, {"citation_id": c["citation_id"], "citation_url": c["url"]}, c["url"], None, None))
            if len(ev) == 3:
                break
        cands.append({
            "key": "thin_third_party_evidence", "kind": "loss",
            "affected": len({c["response_id"] for c in ex}),
            "title": "Sources engines cite about Kasparro are job listings, not independent reviews",
            "pattern": (f"Citation occurrences pointing at Kasparro pages by domain: "
                        f"{_listing((d['domain'], d['n']) for d in tp)}; {own} are kasparro.com itself. No review, "
                        f"comparison or case-study domain appears among them (source support not inspected)."),
            "hypothesis": "Engines fall back to job ads and the homepage because little else about Kasparro is indexed.",
            "test": "Open each cited third-party page (record inspected_at) and classify it; repeat after new coverage.",
            "evidence": ev})

    # --- wins
    rec = [r for r in valid if r["recommended"]]
    rspans = _spans(db, analysis_id, "recommended")
    ev = []
    for r in _pick([r for r in rec if r["response_id"] in rspans]):
        sp = rspans[r["response_id"]]
        t = texts[r["response_id"]]
        exc, s, e = _excerpt(t, sp["char_start"], sp["char_end"], 20)
        ev.append(_ev(r, {"recommended": 1}, exc, s, e))
    if rec:
        cands.append({
            "key": "branded_recommendation", "kind": "win", "affected": len(rec),
            "title": "When asked about by name, Kasparro is sometimes recommended",
            "pattern": f"{_rate_str(len(rec), len(br))} valid branded answers present Kasparro as a suitable option.",
            "hypothesis": "The homepage's clear positioning is retrievable once the name is in the question.",
            "test": "Check which recommended answers cite kasparro.com versus third-party pages.",
            "evidence": ev})

    # Priority: losses affecting most responses first; keep a win only if fewer than 3 losses exist.
    losses = sorted([c for c in cands if c["kind"] == "loss" and c["evidence"]], key=lambda c: -c["affected"])
    wins = [c for c in cands if c["kind"] == "win" and c["evidence"]]
    ranked = losses + wins
    chosen = ranked[:3]
    for i, d in enumerate(chosen, start=1):
        d["id"] = f"D{i}"
    context = {
        "prioritisation_rule": "losses ranked by number of affected responses, then wins; the analyst may swap in "
                               "an alternative candidate during review",
        "alternative_candidates": [{**c, "id": f"C{i}"} for i, c in enumerate(ranked[3:], start=1)],
        "unbranded_top_cited_domains": [
        {"domain": d["domain"], "n": d["n"]} for d in db.all(
            "SELECT c.domain, COUNT(*) AS n FROM citations c JOIN response_results rr ON rr.response_id = c.response_id "
            "JOIN responses r ON r.response_id = c.response_id JOIN prompts p ON p.prompt_id = r.prompt_id "
            "WHERE rr.analysis_id = ? AND p.is_branded = 0 GROUP BY c.domain ORDER BY n DESC LIMIT 10", (analysis_id,))]}
    return chosen, context


REMEDY_TEMPLATES = {
    "discovery_gap": {
        "title": "Investigate the source gap behind unbranded discovery answers",
        "action": ("Investigation first: take the most-cited domains in unbranded answers (listed in context), "
                   "check whether Kasparro appears on any of them, and identify which content types (comparison "
                   "lists, practitioner posts) carry the named alternatives. Only then plan legitimate third-party "
                   "coverage (case studies, reviews) where Kasparro has evidence to offer."),
        "expected_benefit": "Explains why Kasparro is absent and targets effort at sources engines actually cite.",
        "effort": "M (1-2 analyst days for the audit)",
        "uncertainty": "High: engines vary run to run and source presence does not guarantee inclusion.",
        "validation": ("Re-run the same 25 unbranded prompts on the same 3 engines and settings at least twice; "
                       "report unbranded inclusion k/75 with Wilson CI against this baseline. No ranking promise."),
    },
    "entity_confusion": {
        "title": "Disambiguate the Kasparro entity",
        "action": ("Review the Organization structured data (no sameAs in the 31 Jul 2026 snapshot) and naming "
                   "consistency ('Kasparro', kasparro.com) on owned and profile pages; add verifiable sameAs "
                   "links for profiles Kasparro actually controls. Proposal only; no website change is authorised here."),
        "expected_benefit": "Fewer answers that describe Kaspr or Kasper when users ask about Kasparro.",
        "effort": "S (structured-data and profile review)",
        "uncertainty": "Medium: Google says no special AI schema is required; other engines are unknown.",
        "validation": "Confusion rate on the 25 branded prompts, per engine, before vs after; target a lower k/n with CI.",
    },
    "negative_characterisation": {
        "title": "Decide and evidence positioning for the segments buyers ask about",
        "action": ("Investigation: separate accurate criticism (scope: D2C/commerce vs B2B SaaS) from evidence "
                   "doubts. Ask Kasparro whether B2B SaaS is in scope; if yes, document it with verifiable "
                   "material; if no, accept those answers as accurate."),
        "expected_benefit": "Distinguishes fixable misrepresentation from correct description of scope.",
        "effort": "S-M (stakeholder decision + content review)",
        "uncertainty": "Medium: depends on a business decision this data cannot make.",
        "validation": "Rate of capability_gap / competitor_preferred negatives in comparison and capability categories.",
    },
    "thin_third_party_evidence": {
        "title": "Build an independent evidence base",
        "action": ("Inventory what independent material exists (reviews, case studies, analyst mentions). Engines "
                   "currently cite job listings and the homepage. Do not fabricate reviews; seek real customer evidence."),
        "expected_benefit": "Gives engines verifiable third-party sources to cite for trust questions.",
        "effort": "L (depends on customers and time)",
        "uncertainty": "High: coverage takes time; effect on answers is unproven.",
        "validation": "Share of branded answers with trust_or_evidence_doubt negatives; share of non-job-listing third-party citations.",
    },
    "branded_recommendation": {
        "title": "Protect what already works for branded queries",
        "action": "Keep homepage claims dated and consistent; monitor branded answers for drift.",
        "expected_benefit": "Preserves current recommendations.",
        "effort": "S",
        "uncertainty": "Medium",
        "validation": "Branded recommendation rate per engine on repeated captures.",
    },
}


def build_remedies(diagnostics: list[dict]) -> list[dict]:
    out = []
    for i, d in enumerate(diagnostics, start=1):
        t = REMEDY_TEMPLATES[d["key"]]
        out.append({"id": f"R{i}", "priority": i, "diagnostic_ids": [d["id"]], "problem": d["title"],
                    "supporting_evidence": [e["response_id"] for e in d["evidence"]], **t})
    return out


def build_report_content(db: DB, analysis_id: str) -> dict:
    a = get_analysis(db, analysis_id)
    diags, context = build_diagnostics(db, analysis_id)
    return {
        "title": "Kasparro AI visibility: snapshot review",
        "summary": "",
        "meta": {"analysis_id": analysis_id, "dataset_id": a["dataset_id"], "execution_mode": a["execution_mode"],
                 "model_id": a["model_id"], "versions": a["versions"], "generated_at": now_iso(),
                 "model_quality_verified": a["model_quality_verified"], "caveat": CAPTURE_CAVEAT},
        "coverage": a["counts"],
        "scores": a["scores"],
        "failures": a["failures"],
        "needs_review": a["needs_review"],
        "diagnostics": diags,
        "remedies": build_remedies(diags),
        "context": context,
        "notes": "",
        "reviewer_checklist": [
            "Every diagnostic cites response IDs whose stored labels support it",
            "Excerpts match the archived answer at the given offsets",
            "Denominators, coverage and failures are shown; failed responses are not counted as absent",
            "Remedies follow from a diagnostic, state uncertainty and a measurable validation step",
            "No invented Kasparro facts, no promised ranking improvement",
            "Execution mode is labelled; replay/stub results are not presented as model quality",
        ],
    }
