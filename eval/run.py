"""One command: python -m eval.run   (writes eval/report.md and eval/results.json)

Uses a fresh SQLite database under eval/out/ (never the app database or Neon).
EVAL_MODE=stub|replay|local|live picks the model adapter (default: LLM_MODE, else stub).
Model-quality numbers are marked unverified unless the mode is local or live.
"""
from __future__ import annotations

import contextlib
import copy
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import baseline, grader  # noqa: E402
from kvis import RULES_VERSION, rules  # noqa: E402
from kvis.auth import Identity  # noqa: E402
from kvis.config import load_settings  # noqa: E402
from kvis.db import connect, init_db  # noqa: E402
from kvis.ingest import import_records, load_pack  # noqa: E402
from kvis.llm.classifier import Budget, classify, make_adapter  # noqa: E402
from kvis.merge import apply_guards, deterministic_absent  # noqa: E402
from kvis.pipeline import get_analysis, result_rows, run_batch, start_analysis  # noqa: E402
from kvis.report_builder import build_report_content  # noqa: E402

OUT = ROOT / "eval" / "out"
GOLD = ROOT / "eval" / "gold" / "v1" / "cases.json"
WHO = Identity("eval-runner", "analyst")


@contextlib.contextmanager
def rules_v1():
    """Reproduce rules_v1 (before fix F1): no lookalike-entity detection at all."""
    saved = rules.LOOKALIKE_TEXT_RE, rules.LOOKALIKE_DOMAIN_RE
    never = re.compile(r"(?!x)x")
    rules.LOOKALIKE_TEXT_RE, rules.LOOKALIKE_DOMAIN_RE = never, never
    try:
        yield
    finally:
        rules.LOOKALIKE_TEXT_RE, rules.LOOKALIKE_DOMAIN_RE = saved


def case_inputs(db, case: dict) -> tuple[str, str, str | None, list[dict]]:
    if case.get("synthetic"):
        return case["prompt_text"], case["answer_text"], None, []
    r = db.one("SELECT r.answer_text, r.answer_markdown, p.text FROM responses r JOIN prompts p ON "
               "p.prompt_id = r.prompt_id WHERE r.response_id = ?", (case["response_id"],))
    cits = db.all("SELECT * FROM citations WHERE response_id = ?", (case["response_id"],))
    return r["text"], r["answer_text"], r["answer_markdown"], cits


def predict_pipeline(db, settings, adapter, budget, case: dict, lookalike_aware: bool = True) -> dict:
    prompt, text, md, cits = case_inputs(db, case)
    if not lookalike_aware:
        cits = [{**c, "is_lookalike": 0} for c in cits]
    sig = rules.signals(text, md, cits)
    if not sig.needs_semantic_judgement():
        m = deterministic_absent(sig)
    else:
        out = classify(db, settings, adapter, budget, analysis_id="eval", response_id=case["case_id"],
                       prompt_text=prompt, answer_text=text,
                       rule_hits={"kasparro_mentions": len(sig.brand_hits), "owned_citations": sig.owned_citations,
                                  "lookalike_names": sorted({h[2] for h in sig.lookalike_hits})[:5],
                                  "windows": sig.windows[:3]},
                       stub_context={"answer_text": text, "lookalike_hits": sig.lookalike_hits,
                                     "competitors_seen": sig.competitors_seen})
        db.commit()
        if out.output is None:
            return {"status": "failed", "failure_code": out.failure_code, "competitors": [], "evidence": []}
        m = apply_guards(out.output, sig, text)
    show_pos = m.mentioned and not m.entity_confusion
    return {"status": m.status, "mentioned": m.mentioned, "recommended": m.recommended, "negative": m.negative,
            "entity_confusion": m.entity_confusion, "negative_types": m.negative_types, "competitors": m.competitors,
            "position": sig.position if show_pos else None, "owned_citations": sig.owned_citations,
            "evidence": [e for e in m.evidence if e["origin"] == "llm"], "review_reasons": m.review_reasons}


def fmt(v):
    return "–" if v is None else v


def label_table(g: dict) -> str:
    lines = ["| label | support | TP | FP | FN | precision | recall | F1 | agreement |", "|---|---|---|---|---|---|---|---|---|"]
    for lab, m in g["labels"].items():
        lines.append(f"| {lab} | {m['support']} | {m['tp']} | {m['fp']} | {m['fn']} | {fmt(m['precision'])} | "
                     f"{fmt(m['recall'])} | {fmt(m['f1'])} | {fmt(m['agreement'])} |")
    return "\n".join(lines)


def main() -> int:
    settings = load_settings()
    mode = os.environ.get("EVAL_MODE", settings.llm_mode or "stub")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    settings.database_url = ""                    # eval never touches the app DB / Neon
    settings.sqlite_path = str(OUT / "eval.db")
    settings.analysis_time_budget_s = 3600
    init_db(settings)
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    cases = gold["cases"]
    results: dict = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": mode,
                     "model_quality_verified": mode in ("local", "live"), "gold_version": gold["gold_version"],
                     "gold_reviewed_by": gold["reviewed_by"], "rules_version": RULES_VERSION}

    with connect(settings) as db:
        import_records(db, settings, load_pack(settings.pack_dir), WHO.actor, "pack")
        adapter = make_adapter(mode, settings)
        results["model_id"] = adapter.model_id
        budget = Budget(500, settings.live_budget_usd if mode == "live" else float("inf"))
        texts, base_preds, pipe_preds = {}, {}, {}
        for c in cases:
            prompt, text, _, _ = case_inputs(db, c)
            texts[c["case_id"]] = text
            gq = [e for e in c.get("evidence", []) if not rules.locate_quote(text, e["quote"])]
            if gq:
                raise SystemExit(f"gold quote not found verbatim in {c['case_id']}: {gq}")
            base_preds[c["case_id"]] = baseline.predict(prompt, text)
            pipe_preds[c["case_id"]] = predict_pipeline(db, settings, adapter, budget, c)

        splits = {}
        for split in ("dev", "test"):
            sc = [c for c in cases if c["split"] == split]
            splits[split] = {"cases": [c["case_id"] for c in sc],
                             "baseline": grader.grade(sc, base_preds, texts),
                             "pipeline": grader.grade(sc, pipe_preds, texts)}
        results["splits"] = splits
        results["predictions"] = {cid: {"baseline": {k: v for k, v in base_preds[cid].items() if k != "evidence"},
                                        "pipeline": {k: v for k, v in pipe_preds[cid].items() if k != "evidence"}}
                                  for cid in base_preds}

        # ---- failure F1 -> fix -> regression (rules_v1 had no lookalike detection)
        f1 = {}
        for cid in ("G05", "G06"):
            c = next(x for x in cases if x["case_id"] == cid)
            with rules_v1():
                before = predict_pipeline(db, settings, adapter, budget, c, lookalike_aware=False)
            after = predict_pipeline(db, settings, adapter, budget, c)
            f1[cid] = {"split": c["split"], "gold_entity_confusion": c["expected"]["entity_confusion"],
                       "rules_v1": {k: before.get(k) for k in ("status", "mentioned", "entity_confusion")},
                       "rules_v2": {k: after.get(k) for k in ("status", "mentioned", "entity_confusion")}}
        results["failure_F1"] = f1

        # ---- end-to-end run on all 150 responses, current mode
        a, _ = start_analysis(db, settings, WHO, db.one("SELECT dataset_id FROM datasets")["dataset_id"], mode,
                              None, None, run_now=False)
        a = run_batch(db, settings, a["analysis_id"], time_budget_s=3600)
        results["end_to_end"] = {"analysis_id": a["analysis_id"], "status": a["status"], "counts": a["counts"],
                                 "failures": a["failures"][:20]}
        # ---- end-to-end with injected failures (stub only): failures must stay visible
        scen = OUT / "scenarios.json"
        some = [r["response_id"] for r in db.all("SELECT r.response_id FROM responses r JOIN prompts p ON "
                                                   "p.prompt_id = r.prompt_id WHERE p.is_branded = 1 "
                                                   "ORDER BY r.response_id LIMIT 4")]
        scen.write_text(json.dumps({"by_response_id": dict(zip(some, ["permanent_timeout", "empty", "malformed",
                                                                      "transient_timeout"]))}))
        s2 = copy.copy(settings)
        s2.stub_scenarios_path = str(scen)
        fa, _ = start_analysis(db, s2, WHO, a["dataset_id"], "stub", None, None, run_now=False)
        fa = run_batch(db, s2, fa["analysis_id"], time_budget_s=3600)
        branded = fa["scores"]["by_segment"]["branded"]
        results["end_to_end_injected_failures"] = {
            "mode": "stub", "status": fa["status"], "counts": fa["counts"], "failures": fa["failures"],
            "branded_denominator": {"eligible": branded["eligible"], "valid": branded["valid"],
                                    "failed": branded["failed"], "needs_review": branded["needs_review"]}}

        # ---- report claims: generated diagnostics + planted bad evidence
        content = build_report_content(db, a["analysis_id"])
        good = grader.check_diagnostics(db, a["analysis_id"], content["diagnostics"], content["remedies"])
        bad_d = copy.deepcopy(content["diagnostics"])
        absent_row = db.one("SELECT rr.response_id, r.prompt_id, r.engine FROM response_results rr JOIN responses r "
                            "ON r.response_id = rr.response_id WHERE rr.analysis_id = ? AND rr.status = 'ok' "
                            "AND rr.mentioned = 0 ORDER BY rr.response_id", (a["analysis_id"],))
        bad_d.append({"id": "DX", "kind": "loss", "title": "PLANTED: engines criticise Kasparro in discovery answers",
                      "pattern": "planted", "hypothesis": "planted", "test": "planted",
                      "evidence": [{"response_id": absent_row["response_id"], "prompt_id": absent_row["prompt_id"],
                                    "engine": absent_row["engine"], "claims": {"negative": 1, "mentioned": 1},
                                    "excerpt": "Kasparro is overpriced", "char_start": 0, "char_end": 21}]})
        bad_r = copy.deepcopy(content["remedies"]) + [{"id": "RX", "priority": 4, "diagnostic_ids": ["D9"],
                                                       "problem": "planted", "supporting_evidence": [],
                                                       "title": "planted", "action": "x", "expected_benefit": "x",
                                                       "effort": "x", "uncertainty": "x", "validation": ""}]
        planted = grader.check_diagnostics(db, a["analysis_id"], bad_d, bad_r)
        results["diagnostic_checks"] = {"generated": good, "planted_bad": planted,
                                        "planted_caught": any(i.get("diagnostic") == "DX" for i in planted["issues"])
                                        and any(i.get("remedy") == "RX" for i in planted["issues"])}

        # ---- deterministic score verification (independent re-implementation)
        rows = result_rows(db, a["analysis_id"])
        stored = get_analysis(db, a["analysis_id"])["scores"]["by_segment"]
        score_check = {}
        for seg, flag in (("branded", 1), ("unbranded", 0)):
            mine = grader.recompute_index([r for r in rows if r["is_branded"] == flag])
            score_check[seg] = {"stored": stored[seg]["visibility_index"]["point"], "recomputed": mine,
                                "match": stored[seg]["visibility_index"]["point"] == mine}
        results["score_verification"] = score_check
        results["diagnostics_generated"] = [{"id": d["id"], "title": d["title"], "affected": d["affected"]}
                                            for d in content["diagnostics"]]

    (ROOT / "eval" / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    (ROOT / "eval" / "report.md").write_text(render(results), encoding="utf-8")
    t = results["splits"]["test"]
    print(f"mode={mode} test pipeline F1: " + ", ".join(f"{k}={v['f1']}" for k, v in t["pipeline"]["labels"].items()))
    print(f"wrote {ROOT / 'eval' / 'report.md'}")
    return 0


def render(r: dict) -> str:
    verified = "VERIFIED (real model)" if r["model_quality_verified"] else \
        "UNVERIFIED: stub/replay mode demonstrates mechanics only; rerun with EVAL_MODE=local or live"
    L = [f"# Evaluation report", "",
         f"- Generated: {r['generated_at']}",
         f"- Execution mode: **{r['mode']}** (model `{r['model_id']}`); model-quality results: **{verified}**",
         f"- Gold set: `{r['gold_version']}` (eval/gold/v1/cases.json); reviewed_by: {r['gold_reviewed_by'] or 'NOT YET SIGNED OFF'}",
         f"- Rules: `{r['rules_version']}`. Grader: deterministic (eval/grader.py); no model grades model output.", ""]
    for split in ("dev", "test"):
        s = r["splits"][split]
        L += [f"## {split} split ({len(s['cases'])} cases: {', '.join(s['cases'])})", ""]
        for sysname in ("baseline", "pipeline"):
            g = s[sysname]
            L += [f"### {sysname}", f"Status counts: {g['status_counts']}", "", label_table(g), "",
                  f"Competitor Jaccard (mean): {g['competitor_jaccard_mean']} · Position exact: {g['position_exact']} · "
                  f"Evidence supported: {g['evidence']['supported']}/{g['evidence']['checked']}"
                  + (f" · unsupported: {g['evidence']['unsupported']}" if g['evidence']['unsupported'] else ""), ""]
            if g["errors"]:
                L += ["Errors: " + "; ".join(f"{e['case_id']}.{e['label']} gold={e['gold']} pred={e['pred']}"
                                             for e in g["errors"]), ""]
    f1 = r["failure_F1"]
    L += ["## Failure F1 → diagnosis → fix → regression", "",
          "**Failure.** With rules_v1 (plain `\\bkasparro\\b` matching, no lookalike handling), Gemini's answers to branded "
          "prompts 014/022/025 contain no 'Kasparro', so they short-circuit to a clean *absent* without any model call. "
          "That hides that the engine answered about **Kaspr**, a different product, and makes Gemini look like it "
          "merely omitted Kasparro.", "",
          "**Diagnosis.** The absence rule assumed 'no brand string' means 'not about the brand'. Branded prompts break that "
          "assumption.", "",
          "**Change.** rules_v2 adds lookalike-entity detection in text and citation domains (Kaspr, Kasper, getkasper.ai, "
          "Kaspersky…), routes such answers to the model step, adds the `entity_confusion` label, and scores a confused "
          "answer as 0 rather than as absent.", "",
          "| case | split | gold confusion | rules_v1 | rules_v2 |", "|---|---|---|---|---|"]
    for cid, v in f1.items():
        L.append(f"| {cid} | {v['split']} | {v['gold_entity_confusion']} | {v['rules_v1']} | {v['rules_v2']} |")
    L += ["", "Regression: G06 (test split, never used for tuning) and `tests/test_rules.py::test_regression_F1_kaspr_answer_is_not_a_clean_absence`.", "",
          "A second real failure (F2) found while building: the first position parser counted any bullet that mentioned "
          "Kasparro as a ranked item (27 'positions' across the run, most of them feature bullets). Fix: an item counts only "
          "if it *starts with* a product name; result 6 positions, spot-checked. Regression: "
          "`tests/test_rules.py::test_position_prose_has_no_rank`.", ""]
    e = r["end_to_end"]
    fi = r["end_to_end_injected_failures"]
    L += ["## End-to-end counts (all 150 responses)", "",
          f"- Mode {r['mode']}: status `{e['status']}`, counts {e['counts']}",
          f"- Stub with injected failures: status `{fi['status']}`, counts {fi['counts']}; branded denominator "
          f"{fi['branded_denominator']} (failed responses excluded from n, not scored 0)", ""]
    d = r["diagnostic_checks"]
    L += ["## Diagnostic and remedy support checks", "",
          f"- Generated report: {d['generated']['evidence_items_checked']} evidence items checked, "
          f"issues: {d['generated']['issues'] or 'none'}",
          f"- Planted unsupported claim + incorrect evidence + orphan remedy: caught = **{d['planted_caught']}**; issues: "
          + "; ".join(f"{i.get('diagnostic') or i.get('remedy')}:{i['issue']}" for i in d["planted_bad"]["issues"]), ""]
    L += ["## Deterministic score verification", "",
          "Visibility index recomputed by an independent implementation in eval/grader.py:", ""]
    for seg, v in r["score_verification"].items():
        L.append(f"- {seg}: stored {v['stored']} vs recomputed {v['recomputed']} → {'match' if v['match'] else 'MISMATCH'}")
    L += ["", "Hand-computed score cases live in `tests/test_scoring.py`.", "",
          "## Limits", "",
          "- 12 real + 2 synthetic cases; the test split has 9 cases, so one error moves a metric a lot. No confidence intervals on P/R.",
          "- One labeller; the draft labels were prepared with an AI assistant and need the candidate's sign-off (`reviewed_by`).",
          "- In stub mode the 'pipeline' is a heuristic stand-in; its numbers say nothing about a real model.",
          "- Evidence support checks that a quote exists and overlaps the gold span or sentence. It does not judge whether the "
          "quote *means* what the label says, and nothing here opens cited web pages.",
          "- One capture per prompt and engine: no repeated-run variability study.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
