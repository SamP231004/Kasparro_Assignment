"""Deterministic grader. It compares predictions with versioned gold labels and checks report claims
against stored data. It never asks a model to judge model output.

Limits (also printed in the report): one labeller (draft labels prepared with an AI assistant, to be
verified by the candidate), small n, no inter-rater agreement, evidence overlap is span/sentence based,
and nothing here verifies that a cited web page supports a claim.
"""
from __future__ import annotations

import json
import re

from kvis.rules import locate_quote

LABELS = ("mentioned", "recommended", "negative", "entity_confusion")
_DROP = {"ai", "dev", "io", "aeo", "geo", "platform", "tool", "toolkit", "visibility", "brand", "radar",
         "analytics", "tracker", "search", "grader", "and", "free"}


def comp_key(name: str) -> str:
    toks = [t for t in re.sub(r"[^a-z0-9 ]", " ", name.lower()).split() if t not in _DROP]
    return toks[0] if toks else name.lower()


def jaccard(a: list[str], b: list[str]) -> float:
    sa, sb = {comp_key(x) for x in a}, {comp_key(x) for x in b}
    if not sa and not sb:
        return 1.0
    return len(sa & sb) / len(sa | sb)


def prf(gold: list[int], pred: list[int]) -> dict:
    tp = sum(1 for g, p in zip(gold, pred) if g and p)
    fp = sum(1 for g, p in zip(gold, pred) if p and not g)
    fn = sum(1 for g, p in zip(gold, pred) if g and not p)
    tn = len(gold) - tp - fp - fn
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if (p == 0 or r == 0) else None)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "support": tp + fn,
            "precision": None if p is None else round(p, 3), "recall": None if r is None else round(r, 3),
            "f1": None if f is None else round(f, 3), "agreement": round((tp + tn) / len(gold), 3) if gold else None}


def _sentence_index(text: str, pos: int) -> int:
    return len(re.findall(r"[.!?]\s|\n", text[:pos]))


def evidence_supported(text: str, gold_ev: list[dict], pred_ev: list[dict], label: str) -> bool:
    """A predicted positive label is supported if one of its quotes is found verbatim in the answer and
    overlaps (or shares a sentence with) a gold quote for the same label. With no gold quote for the
    label, a verbatim quote is required but cannot be checked for relevance."""
    golds = [locate_quote(text, g["quote"]) for g in gold_ev if g["label"] == label]
    golds = [g for g in golds if g]
    for e in pred_ev:
        if e["label"] != label:
            continue
        loc = locate_quote(text, e["quote"])
        if not loc:
            continue
        if not golds:
            return True
        for gs, ge in golds:
            if loc[0] < ge and gs < loc[1]:
                return True
            if _sentence_index(text, loc[0]) == _sentence_index(text, gs):
                return True
    return False


def grade(cases: list[dict], preds: dict[str, dict], texts: dict[str, str]) -> dict:
    """preds: case_id -> prediction (status ok|needs_review|failed). Failed predictions count as 0 for all
    labels, so failures lower recall instead of disappearing."""
    out = {"n": len(cases), "status_counts": {}, "labels": {}, "competitor_jaccard_mean": None,
           "position_exact": None, "evidence": {"checked": 0, "supported": 0, "unsupported": []}, "errors": []}
    for c in cases:
        st = preds[c["case_id"]]["status"]
        out["status_counts"][st] = out["status_counts"].get(st, 0) + 1
    for lab in LABELS:
        gold = [c["expected"][lab] for c in cases]
        pred = [int(preds[c["case_id"]].get(lab) or 0) if preds[c["case_id"]]["status"] != "failed" else 0
                for c in cases]
        out["labels"][lab] = prf(gold, pred)
    js = [jaccard(c["expected"]["competitors"], preds[c["case_id"]].get("competitors") or []) for c in cases]
    out["competitor_jaccard_mean"] = round(sum(js) / len(js), 3) if js else None
    pos = [(c["expected"]["position"], preds[c["case_id"]].get("position")) for c in cases]
    out["position_exact"] = f"{sum(1 for g, p in pos if g == p)}/{len(pos)}"
    for c in cases:
        p = preds[c["case_id"]]
        for lab in ("recommended", "negative", "entity_confusion"):
            if p.get(lab):
                out["evidence"]["checked"] += 1
                ok = evidence_supported(texts[c["case_id"]], c.get("evidence", []), p.get("evidence", []), lab)
                if ok:
                    out["evidence"]["supported"] += 1
                else:
                    out["evidence"]["unsupported"].append({"case_id": c["case_id"], "label": lab,
                                                           "gold_value": c["expected"][lab]})
        for lab in LABELS:
            g, v = c["expected"][lab], (p.get(lab) or 0) if p["status"] != "failed" else None
            if v is None or g != v:
                out["errors"].append({"case_id": c["case_id"], "label": lab, "gold": g, "pred": v,
                                      "status": p["status"]})
    return out


# ---------------- report-claim checks (diagnostics & remedies) ----------------

def check_diagnostics(db, analysis_id: str, diagnostics: list[dict], remedies: list[dict]) -> dict:
    """Every evidence item's claims must match the stored labels for that response in this analysis, and
    its excerpt must equal the archived answer at the stated offsets. Every remedy must reference an
    existing diagnostic and only evidence that diagnostic cites."""
    issues: list[dict] = []
    checked = 0
    for d in diagnostics:
        for e in d.get("evidence", []):
            checked += 1
            row = db.one("SELECT rr.*, r.answer_text FROM response_results rr JOIN responses r ON "
                         "r.response_id = rr.response_id WHERE rr.analysis_id = ? AND rr.response_id = ?",
                         (analysis_id, e["response_id"]))
            if not row:
                issues.append({"diagnostic": d["id"], "response_id": e["response_id"], "issue": "unknown_response"})
                continue
            if row["status"] != "ok":
                issues.append({"diagnostic": d["id"], "response_id": e["response_id"],
                               "issue": f"evidence_from_{row['status']}_result"})
            for k, v in e.get("claims", {}).items():
                if k in ("mentioned", "recommended", "negative", "entity_confusion"):
                    if row[k] is None or int(row[k]) != int(v):
                        issues.append({"diagnostic": d["id"], "response_id": e["response_id"],
                                       "issue": "unsupported_claim", "claim": {k: v}, "stored": row[k]})
                elif k == "negative_types":
                    stored = set(json.loads(row["negative_types_json"] or "[]"))
                    if not set(v) <= stored:
                        issues.append({"diagnostic": d["id"], "response_id": e["response_id"],
                                       "issue": "unsupported_claim", "claim": {k: v}, "stored": sorted(stored)})
                elif k == "competitor_named":
                    if v.lower() not in row["answer_text"].lower():
                        issues.append({"diagnostic": d["id"], "response_id": e["response_id"],
                                       "issue": "competitor_not_in_answer", "claim": {k: v}})
                elif k == "citation_id":
                    cit = db.one("SELECT response_id, url FROM citations WHERE citation_id = ?", (v,))
                    if not cit or cit["response_id"] != e["response_id"]:
                        issues.append({"diagnostic": d["id"], "response_id": e["response_id"],
                                       "issue": "citation_mismatch", "claim": {k: v}})
            if e.get("char_start") is not None:
                actual = row["answer_text"][e["char_start"]:e["char_end"]]
                if actual != e["excerpt"]:
                    issues.append({"diagnostic": d["id"], "response_id": e["response_id"], "issue": "excerpt_mismatch"})
    ids = {d["id"]: {e["response_id"] for e in d.get("evidence", [])} for d in diagnostics}
    for r in remedies:
        for did in r.get("diagnostic_ids", []):
            if did not in ids:
                issues.append({"remedy": r["id"], "issue": "remedy_without_diagnostic", "diagnostic": did})
        allowed = set().union(*(ids.get(d, set()) for d in r.get("diagnostic_ids", []))) if r.get("diagnostic_ids") else set()
        for rid in r.get("supporting_evidence", []):
            if rid not in allowed:
                issues.append({"remedy": r["id"], "issue": "remedy_evidence_not_in_diagnostic", "response_id": rid})
        for f in ("problem", "action", "expected_benefit", "effort", "uncertainty", "validation"):
            if not str(r.get(f, "")).strip():
                issues.append({"remedy": r["id"], "issue": f"missing_{f}"})
    return {"evidence_items_checked": checked, "issues": issues, "passed": not issues}


def recompute_index(rows: list[dict]) -> float | None:
    """Independent re-implementation of scoring_v1 (does not import kvis.scoring)."""
    valid = [r for r in rows if r["status"] == "ok"]
    if not valid:
        return None
    total = 0.0
    for r in valid:
        if r["entity_confusion"]:
            continue
        i, rec, n = int(r["mentioned"]), int(r["recommended"]), int(r["negative"])
        c = 1 if (r["owned_citation_count"] or 0) > 0 else 0
        total += 0.40 * i + 0.35 * rec + 0.15 * (1 if i and not n else 0) + 0.10 * c
    return round(100 * total / len(valid), 2)
