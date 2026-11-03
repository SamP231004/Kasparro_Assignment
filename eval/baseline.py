"""Simple rule-based baseline: keyword regexes on sentences that contain "Kasparro". No model, no guards."""
from __future__ import annotations

import re

from kvis.rules import find_competitors

SENT = re.compile(r"(?<=[.!?])\s+|\n+")
REC = re.compile(r"\b(recommend\w*|best|top choice|go with|consider|worth)\b", re.I)
NEG = re.compile(r"\b(not|limited|lack\w*|however|but|no)\b", re.I)


def predict(prompt_text: str, answer_text: str) -> dict:
    sents = [s for s in SENT.split(answer_text) if re.search(r"\bkasparro\b", s, re.I)]
    rec = [s for s in sents if REC.search(s)]
    neg = [s for s in sents if NEG.search(s)]
    return {
        "status": "ok",
        "mentioned": int(bool(sents)),
        "recommended": int(bool(rec)),
        "negative": int(bool(neg)),
        "entity_confusion": 0,              # the baseline has no concept of lookalike entities
        "competitors": find_competitors(answer_text),
        "position": None,                   # the baseline does not parse lists
        "evidence": ([{"label": "recommended", "quote": rec[0][:300]}] if rec else []) +
                    ([{"label": "negative", "quote": neg[0][:300]}] if neg else []),
    }
