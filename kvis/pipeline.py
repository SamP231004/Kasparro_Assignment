"""Analysis runs: create, process in time-budgeted batches (serverless-friendly), finalise, view.

Every response in the dataset gets a result row: ok | needs_review | failed | skipped (pending until processed).
Each row is committed on its own, so one bad record never erases valid results.
"""
from __future__ import annotations

import hashlib
import json
import time

from . import CATEGORY_VERSION, PROMPT_TEMPLATE_VERSION, RULES_VERSION, SCORING_VERSION, rules
from .auth import Identity
from .config import PKG, VALID_MODES, Settings
from .db import DB, new_id, now_iso
from .errors import ApiError, conflict, not_found
from .llm.classifier import SYSTEM_PROMPT, Budget, ModeUnavailable, classify, make_adapter
from .merge import Merged, apply_guards, deterministic_absent
from .scoring import components, response_score, score_report


def config_fingerprint(mode: str, model_id: str) -> str:
    from .scoring import WEIGHTS

    blob = json.dumps({"rules": RULES_VERSION, "prompt": PROMPT_TEMPLATE_VERSION,
                       "prompt_sha": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
                       "scoring": SCORING_VERSION, "weights": WEIGHTS, "categories": CATEGORY_VERSION,
                       "categories_sha": hashlib.sha256((PKG / "config" / "categories_v1.json").read_bytes()).hexdigest(),
                       "mode": mode, "model": model_id}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def start_analysis(db: DB, settings: Settings, who: Identity, dataset_id: str, mode: str | None,
                   response_ids: list[str] | None, idempotency_key: str | None,
                   record_replay: bool = False, run_now: bool = True) -> tuple[dict, int]:
    if not db.one("SELECT dataset_id FROM datasets WHERE dataset_id = ?", (dataset_id,)):
        raise not_found("dataset", dataset_id)
    mode = (mode or settings.llm_mode).lower()
    if mode not in VALID_MODES:
        raise ApiError(422, "INVALID_MODE", f"mode must be one of {list(VALID_MODES)}")
    if idempotency_key:
        prev = db.one("SELECT analysis_id FROM analysis_runs WHERE idempotency_key = ?", (idempotency_key,))
        if prev:
            return get_analysis(db, prev["analysis_id"]) | {"idempotent_replay": True}, 200
    try:
        adapter = make_adapter(mode, settings)
    except ModeUnavailable as exc:
        raise conflict("MODE_NOT_CONFIGURED", str(exc), mode=mode) from exc

    members = [r["response_id"] for r in db.all(
        "SELECT response_id FROM dataset_responses WHERE dataset_id = ? ORDER BY response_id", (dataset_id,))]
    selected = set(members)
    if response_ids is not None:
        unknown = sorted(set(response_ids) - set(members))
        if unknown:
            raise ApiError(422, "UNKNOWN_RESPONSE_IDS", "response_ids not in dataset", {"unknown": unknown[:50]})
        selected = set(response_ids)

    analysis_id = new_id("an")
    budget_calls = max(1, len(selected)) * (1 + settings.llm_max_retries) * settings.max_calls_factor
    db.execute(
        "INSERT INTO analysis_runs (analysis_id, dataset_id, status, llm_mode, model_id, prompt_template_version, "
        "rules_version, scoring_version, category_version, config_sha256, idempotency_key, counts_json, "
        "scores_json, llm_calls_made, llm_call_budget, cost_usd, started_by, started_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (analysis_id, dataset_id, "partial", mode, adapter.model_id, PROMPT_TEMPLATE_VERSION, RULES_VERSION,
         SCORING_VERSION, CATEGORY_VERSION, config_fingerprint(mode, adapter.model_id), idempotency_key,
         "{}", None, 0, budget_calls, 0.0, who.actor, now_iso()))
    ts = now_iso()
    db.executemany(
        "INSERT INTO response_results (analysis_id, response_id, status, failure_code, failure_detail, updated_at) "
        "VALUES (?,?,?,?,?,?)",
        [(analysis_id, rid, "pending" if rid in selected else "skipped",
          None if rid in selected else "not_selected",
          None if rid in selected else "excluded by response_ids filter", ts) for rid in members])
    db.audit(who.actor, who.role, "analysis.start", analysis_id, "created", {"mode": mode, "n": len(selected)})
    db.commit()
    if run_now:
        run_batch(db, settings, analysis_id, record_replay=record_replay)
    return get_analysis(db, analysis_id), 201


def run_batch(db: DB, settings: Settings, analysis_id: str, record_replay: bool = False,
              time_budget_s: float | None = None) -> dict:
    run = db.one("SELECT * FROM analysis_runs WHERE analysis_id = ?", (analysis_id,))
    if not run:
        raise not_found("analysis", analysis_id)
    if run["status"] != "partial":
        return get_analysis(db, analysis_id)
    adapter = make_adapter(run["llm_mode"], settings)
    budget = Budget(run["llm_call_budget"], settings.live_budget_usd if run["llm_mode"] == "live" else float("inf"),
                    run["llm_calls_made"], run["cost_usd"])
    deadline = time.monotonic() + (time_budget_s if time_budget_s is not None else settings.analysis_time_budget_s)
    pending = db.all(
        "SELECT rr.response_id, r.answer_text, r.answer_markdown, r.engine, p.text AS prompt_text "
        "FROM response_results rr JOIN responses r ON r.response_id = rr.response_id "
        "JOIN prompts p ON p.prompt_id = r.prompt_id "
        "WHERE rr.analysis_id = ? AND rr.status = 'pending' ORDER BY rr.response_id", (analysis_id,))
    cits_by_resp: dict[str, list[dict]] = {}
    for c in db.all("SELECT c.* FROM citations c JOIN response_results rr ON rr.response_id = c.response_id "
                    "WHERE rr.analysis_id = ? AND rr.status = 'pending' ORDER BY c.response_id, c.ord", (analysis_id,)):
        cits_by_resp.setdefault(c["response_id"], []).append(c)
    for i, row in enumerate(pending):
        if i > 0 and time.monotonic() > deadline:  # always progress by at least one row per batch
            break
        calls_before = budget.calls
        try:
            _analyse_one(db, settings, adapter, budget, analysis_id, row, record_replay,
                         cits_by_resp.get(row["response_id"], []))
        except Exception as exc:  # isolate: one bad record must not erase valid results
            db.rollback()
            db.execute("UPDATE response_results SET status='failed', failure_code='internal_error', "
                       "failure_detail=?, updated_at=? WHERE analysis_id=? AND response_id=?",
                       (f"{type(exc).__name__}: {str(exc)[:200]}", now_iso(), analysis_id, row["response_id"]))
        if budget.calls != calls_before:
            db.execute("UPDATE analysis_runs SET llm_calls_made = ?, cost_usd = ? WHERE analysis_id = ?",
                       (budget.calls, budget.cost, analysis_id))
        db.commit()  # per row: a crash or timeout later never loses finished rows
    left = db.one("SELECT COUNT(*) AS n FROM response_results WHERE analysis_id = ? AND status = 'pending'",
                  (analysis_id,))["n"]
    if left == 0:
        finalise(db, settings, analysis_id)
    return get_analysis(db, analysis_id)


def _analyse_one(db: DB, settings: Settings, adapter, budget: Budget, analysis_id: str, row: dict,
                 record_replay: bool, citations: list[dict]) -> None:
    rid, text = row["response_id"], row["answer_text"]
    sig = rules.signals(text, row["answer_markdown"], citations)
    llm_json = None
    if not sig.needs_semantic_judgement():
        merged, decided_by = deterministic_absent(sig), "rules"
    else:
        rule_hits = {"kasparro_mentions": len(sig.brand_hits), "owned_citations": sig.owned_citations,
                     "lookalike_names": sorted({h[2] for h in sig.lookalike_hits})[:5],
                     "windows": sig.windows[:3]}
        stub_ctx = {"answer_text": text, "lookalike_hits": sig.lookalike_hits,
                    "competitors_seen": sig.competitors_seen}
        out = classify(db, settings, adapter, budget, analysis_id=analysis_id, response_id=rid,
                       prompt_text=row["prompt_text"], answer_text=text, rule_hits=rule_hits,
                       stub_context=stub_ctx, record_replay=record_replay)
        if out.output is None:
            status = "skipped" if out.failure_code == "input_too_large" else "failed"
            db.execute(
                "UPDATE response_results SET status=?, failure_code=?, failure_detail=?, decided_by=?, "
                "rule_signals_json=?, llm_output_json=?, owned_citation_count=?, citation_count_occ=?, "
                "citation_count_unique=?, updated_at=? WHERE analysis_id=? AND response_id=?",
                (status, out.failure_code, out.failure_detail, "llm+rules", json.dumps(sig.as_dict()),
                 json.dumps({"raw_excerpt": out.raw_text}) if out.raw_text else None, sig.owned_citations,
                 sig.citation_count_occ, sig.citation_count_unique, now_iso(), analysis_id, rid))
            return
        merged, decided_by = apply_guards(out.output, sig, text), "llm+rules"
        llm_json = out.output.model_dump_json()
    _write(db, analysis_id, rid, merged, sig, decided_by, llm_json)


def _write(db: DB, analysis_id: str, rid: str, m: Merged, sig: rules.Signals, decided_by: str,
           llm_json: str | None) -> None:
    show_pos = m.mentioned and not m.entity_confusion
    row = {"mentioned": m.mentioned, "recommended": m.recommended, "negative": m.negative,
           "entity_confusion": m.entity_confusion, "owned_citation_count": sig.owned_citations}
    comp = components(row)
    score = response_score(comp) if m.status == "ok" else None
    db.execute(
        "UPDATE response_results SET status=?, failure_code=NULL, failure_detail=NULL, decided_by=?, mentioned=?, "
        "recommended=?, negative=?, entity_confusion=?, negative_types_json=?, confused_with=?, competitors_json=?, "
        "kasparro_position=?, position_basis=?, list_size=?, owned_citation_count=?, citation_count_occ=?, "
        "citation_count_unique=?, rule_signals_json=?, llm_output_json=?, components_json=?, score=?, "
        "review_reasons_json=?, updated_at=? WHERE analysis_id=? AND response_id=?",
        (m.status, decided_by, m.mentioned, m.recommended, m.negative, m.entity_confusion,
         json.dumps(m.negative_types), m.confused_with, json.dumps(m.competitors, ensure_ascii=False),
         sig.position if show_pos else None, sig.position_basis if show_pos else ("not_listed" if not m.mentioned else sig.position_basis),
         sig.list_size if show_pos else None, sig.owned_citations, sig.citation_count_occ, sig.citation_count_unique,
         json.dumps(sig.as_dict()), llm_json, json.dumps(comp), score, json.dumps(m.review_reasons), now_iso(),
         analysis_id, rid))
    db.executemany(  # rows are processed once (pending -> final), so there are no earlier spans to replace
        "INSERT INTO evidence_spans (span_id, analysis_id, response_id, label, source_field, char_start, char_end, "
        "quote, verified, origin) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(new_id("ev"), analysis_id, rid, e["label"], "answer_text", e["char_start"], e["char_end"], e["quote"],
          e["verified"], e["origin"]) for e in m.evidence])


def result_rows(db: DB, analysis_id: str) -> list[dict]:
    rows = db.all(
        "SELECT rr.*, r.engine, r.prompt_id, r.model_version, p.is_branded, p.category, p.text AS prompt_text "
        "FROM response_results rr JOIN responses r ON r.response_id = rr.response_id "
        "JOIN prompts p ON p.prompt_id = r.prompt_id WHERE rr.analysis_id = ? ORDER BY r.prompt_id, r.engine",
        (analysis_id,))
    for r in rows:
        r["competitors"] = json.loads(r["competitors_json"]) if r.get("competitors_json") else []
        r["negative_types"] = json.loads(r["negative_types_json"]) if r.get("negative_types_json") else []
        r["review_reasons"] = json.loads(r["review_reasons_json"]) if r.get("review_reasons_json") else []
    return rows


def response_detail(db: DB, analysis_id: str, response_id: str) -> dict:
    """Everything a reviewer needs to see why one response was labelled as it was."""
    row = next((r for r in result_rows(db, analysis_id) if r["response_id"] == response_id), None)
    if row is None:
        raise not_found("response result", f"{analysis_id}/{response_id}")
    resp = db.one("SELECT * FROM responses WHERE response_id = ?", (response_id,))
    cits = db.all("SELECT citation_id, ord, citation_type, url, url_normalized, domain, title, source_name, "
                  "publication_date, is_owned, url_mentions_brand, is_lookalike FROM citations "
                  "WHERE response_id = ? ORDER BY ord", (response_id,))
    calls = db.all("SELECT attempt, mode, model_id, latency_ms, input_tokens, output_tokens, cost_usd, outcome, error, "
                   "created_at FROM llm_calls WHERE analysis_id = ? AND response_id = ? ORDER BY created_at, attempt",
                   (analysis_id, response_id))
    ev = db.all("SELECT label, quote, char_start, char_end, verified, origin FROM evidence_spans "
                "WHERE analysis_id = ? AND response_id = ?", (analysis_id, response_id))
    return {
        "result": {k: row.get(k) for k in row if not k.endswith("_json")} | {
            "rule_signals": json.loads(row["rule_signals_json"]) if row.get("rule_signals_json") else None,
            "llm_output": json.loads(row["llm_output_json"]) if row.get("llm_output_json") else None,
            "components": json.loads(row["components_json"]) if row.get("components_json") else None},
        "evidence": ev,
        "response": {k: resp[k] for k in ("response_id", "prompt_id", "engine", "engine_name", "answer_text",
                                          "provider_timestamp", "archive_stored_at", "capture_route",
                                          "provider_api_version", "provider_task_id")}
                    | {"model_version": resp["model_version"] or "unknown",
                       "settings": json.loads(resp["settings_json"]) if resp["settings_json"] else None},
        "citations": cits,
        "citation_support": "unverified (no cited page was opened)",
        "llm_calls": calls,
        "provider_payload_archived": bool(db.one("SELECT 1 AS x FROM provider_payloads WHERE response_id = ?",
                                                 (response_id,))),
    }


def finalise(db: DB, settings: Settings, analysis_id: str) -> None:
    rows = result_rows(db, analysis_id)
    scores = score_report(rows, settings.min_coverage)
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("ok", "needs_review", "failed", "skipped", "pending")}
    counts["eligible"] = len(rows)
    status = "completed_with_failures" if counts["failed"] else "completed"
    db.execute("UPDATE analysis_runs SET status=?, counts_json=?, scores_json=?, finished_at=? WHERE analysis_id=?",
               (status, json.dumps(counts), json.dumps(scores), now_iso(), analysis_id))
    db.commit()


def get_analysis(db: DB, analysis_id: str, include_results: bool = False) -> dict:
    run = db.one("SELECT * FROM analysis_runs WHERE analysis_id = ?", (analysis_id,))
    if not run:
        raise not_found("analysis", analysis_id)
    live_counts = {r["status"]: r["n"] for r in db.all(
        "SELECT status, COUNT(*) AS n FROM response_results WHERE analysis_id = ? GROUP BY status", (analysis_id,))}
    failures = db.all("SELECT response_id, status, failure_code, failure_detail FROM response_results "
                      "WHERE analysis_id = ? AND status IN ('failed','skipped') ORDER BY response_id", (analysis_id,))
    review = db.all("SELECT response_id, review_reasons_json FROM response_results "
                    "WHERE analysis_id = ? AND status = 'needs_review' ORDER BY response_id", (analysis_id,))
    body = {
        "analysis_id": run["analysis_id"], "dataset_id": run["dataset_id"], "status": run["status"],
        "execution_mode": run["llm_mode"], "model_id": run["model_id"],
        "versions": {"prompt_template": run["prompt_template_version"], "rules": run["rules_version"],
                     "scoring": run["scoring_version"], "categories": run["category_version"],
                     "config_sha256": run["config_sha256"]},
        "counts": {"eligible": sum(live_counts.values()), **{s: live_counts.get(s, 0) for s in
                   ("ok", "needs_review", "failed", "skipped", "pending")}},
        "llm": {"calls_made": run["llm_calls_made"], "call_budget": run["llm_call_budget"],
                "cost_usd": round(run["cost_usd"] or 0, 6),
                **(db.one("SELECT COALESCE(SUM(latency_ms), 0) AS total_latency_ms, "
                          "COALESCE(SUM(input_tokens), 0) AS input_tokens, COALESCE(SUM(output_tokens), 0) AS output_tokens "
                          "FROM llm_calls WHERE analysis_id = ?", (analysis_id,)) or {})},
        "started_by": run["started_by"], "started_at": run["started_at"], "finished_at": run["finished_at"],
        "failures": failures,
        "needs_review": [{"response_id": r["response_id"], "reasons": json.loads(r["review_reasons_json"] or "[]")}
                         for r in review],
        "scores": json.loads(run["scores_json"]) if run["scores_json"] else None,
        # replay serves outputs recorded from a real local/live model (recording is only allowed in those modes)
        "model_quality_verified": run["llm_mode"] in ("local", "live")
        or (run["llm_mode"] == "replay" and run["model_id"] not in (None, "replay:empty")),
    }
    if run["status"] == "partial":
        body["next"] = f"POST /api/analyses/{analysis_id}/continue"
    if include_results:
        rows = result_rows(db, analysis_id)
        ev = db.all("SELECT response_id, label, quote, char_start, char_end, verified, origin FROM evidence_spans "
                    "WHERE analysis_id = ?", (analysis_id,))
        by: dict[str, list] = {}
        for e in ev:
            by.setdefault(e["response_id"], []).append({k: e[k] for k in e if k != "response_id"})
        keep = ("response_id", "prompt_id", "prompt_text", "engine", "model_version", "is_branded", "category", "status",
                "failure_code", "failure_detail", "decided_by", "mentioned", "recommended", "negative",
                "entity_confusion", "negative_types", "confused_with", "competitors", "kasparro_position",
                "position_basis", "list_size", "owned_citation_count", "citation_count_occ",
                "citation_count_unique", "score", "review_reasons")
        body["results"] = [{**{k: r.get(k) for k in keep},
                            "model_version": r.get("model_version") or "unknown",
                            "evidence": by.get(r["response_id"], [])} for r in rows]
    return body
