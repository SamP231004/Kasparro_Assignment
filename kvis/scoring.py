"""Transparent visibility scoring (scoring_v1). Pure functions over stored per-response results.

Per valid response, with components I mentioned, R recommended, N negative, C owned citation present,
X entity confusion:
    s = 0                                           if X
    s = 0.40*I + 0.35*R + 0.15*(I and not N) + 0.10*C   otherwise          (0..1)
Visibility Index = 100 * mean(s) over VALID responses of a segment.

* Valid = status "ok". failed / skipped / pending are excluded from n and reported; never scored 0.
* needs_review rows are excluded from the point estimate and bound it: low counts them as s=0, high as s=1.
* Coverage = valid / eligible. Below MIN_COVERAGE the index is null with reason "insufficient_coverage".
* Branded and unbranded prompts are never pooled into one headline.
"""
from __future__ import annotations

import math
from collections import defaultdict
from itertools import combinations

from . import SCORING_VERSION

WEIGHTS = {"included": 0.40, "recommended": 0.35, "included_not_negative": 0.15, "owned_citation": 0.10}
STATUSES = ("ok", "needs_review", "failed", "skipped", "pending")


def components(row: dict) -> dict:
    i = int(bool(row.get("mentioned")))
    r = int(bool(row.get("recommended")))
    n = int(bool(row.get("negative")))
    c = int((row.get("owned_citation_count") or 0) > 0)
    x = int(bool(row.get("entity_confusion")))
    return {"included": i, "recommended": r, "negative": n, "included_not_negative": int(i and not n),
            "owned_citation": c, "entity_confusion": x}


def response_score(comp: dict) -> float:
    if comp["entity_confusion"]:
        return 0.0
    return round(sum(WEIGHTS[k] * comp[k] for k in WEIGHTS), 6)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def metrics(rows: list[dict], min_coverage: float = 0.8) -> dict:
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    eligible = len(rows)
    valid = [r for r in rows if r["status"] == "ok"]
    review = [r for r in rows if r["status"] == "needs_review"]
    n = len(valid)
    comps = [components(r) for r in valid]
    scores = [response_score(c) for c in comps]
    coverage = round(n / eligible, 4) if eligible else None
    out = {
        "eligible": eligible, **counts, "valid": n, "coverage": coverage,
        "rates": {
            "inclusion": _rate(sum(c["included"] for c in comps), n),
            "recommendation": _rate(sum(c["recommended"] for c in comps), n),
            "negative": _rate(sum(c["negative"] for c in comps), n),
            "owned_citation": _rate(sum(c["owned_citation"] for c in comps), n),
            "entity_confusion": _rate(sum(c["entity_confusion"] for c in comps), n),
        },
    }
    listed = [r["kasparro_position"] for r in valid if r.get("kasparro_position") is not None]
    out["position"] = {"listed_k": len(listed), "n": n,
                       "mean_position": round(sum(listed) / len(listed), 2) if listed else None,
                       "note": "only explicit lists/tables naming >=2 products; prose mentions have no rank"}
    if not eligible or n == 0 or (coverage is not None and coverage < min_coverage):
        out["visibility_index"] = {"point": None, "low": None, "high": None,
                                   "reason": "insufficient_coverage" if eligible else "no_eligible_responses"}
    else:
        point = 100 * sum(scores) / n
        tot = n + len(review)
        low = 100 * sum(scores) / tot
        high = 100 * (sum(scores) + len(review)) / tot
        out["visibility_index"] = {"point": round(point, 2), "low": round(low, 2), "high": round(high, 2),
                                   "reason": None}
    return out


def paired_engine_inclusion(rows: list[dict]) -> list[dict]:
    """Same prompt across engines: only prompts where both engines have a valid result."""
    by_prompt: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        if r["status"] == "ok":
            by_prompt[r["prompt_id"]][r["engine"]] = components(r)
    out = []
    for a, b in combinations(("aimode", "chatgpt", "gemini"), 2):
        pairs = [(v[a], v[b]) for v in by_prompt.values() if a in v and b in v]
        out.append({"engines": [a, b], "n_prompts": len(pairs),
                    "both_included": sum(1 for x, y in pairs if x["included"] and y["included"]),
                    f"only_{a}": sum(1 for x, y in pairs if x["included"] and not y["included"]),
                    f"only_{b}": sum(1 for x, y in pairs if y["included"] and not x["included"]),
                    "neither": sum(1 for x, y in pairs if not x["included"] and not y["included"]),
                    "both_recommended": sum(1 for x, y in pairs if x["recommended"] and y["recommended"])})
    return out


def score_report(rows: list[dict], min_coverage: float = 0.8) -> dict:
    """rows: response_results joined with prompts (is_branded, category) and responses (engine)."""
    seg = lambda r: "branded" if r["is_branded"] else "unbranded"  # noqa: E731
    groups: dict[str, dict[str, list[dict]]] = {"segment": defaultdict(list), "segment_engine": defaultdict(list),
                                                "category": defaultdict(list), "engine": defaultdict(list)}
    for r in rows:
        groups["segment"][seg(r)].append(r)
        groups["segment_engine"][f"{seg(r)}|{r['engine']}"].append(r)
        groups["category"][f"{seg(r)}|{r.get('category') or 'uncategorised'}"].append(r)
        groups["engine"][r["engine"]].append(r)
    competitor_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["status"] == "ok":
            for c in r.get("competitors") or []:
                competitor_counts[seg(r)][c] += 1
    return {
        "scoring_version": SCORING_VERSION,
        "formula": "s = 0 if entity_confusion else 0.40*I + 0.35*R + 0.15*(I and not N) + 0.10*C; index = 100*mean(s)",
        "weights": WEIGHTS,
        "min_coverage": min_coverage,
        "denominator_rule": "valid (status=ok) responses; failed/skipped/pending excluded and reported; "
                            "needs_review excluded from point, bounds use s=0/s=1",
        "overall_counts": metrics(rows, min_coverage) | {"note": "counts only; do not read the pooled index as a headline"},
        "by_segment": {k: metrics(v, min_coverage) for k, v in sorted(groups["segment"].items())},
        "by_segment_engine": {k: metrics(v, min_coverage) for k, v in sorted(groups["segment_engine"].items())},
        "by_category": {k: metrics(v, min_coverage) for k, v in sorted(groups["category"].items())},
        "paired_engine_inclusion": {s: paired_engine_inclusion([r for r in rows if seg(r) == s])
                                    for s in ("branded", "unbranded")},
        "competitor_mentions_valid_responses": {s: dict(sorted(c.items(), key=lambda kv: -kv[1])[:15])
                                                for s, c in competitor_counts.items()},
    }
