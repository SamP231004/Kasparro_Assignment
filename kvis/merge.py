"""Deterministic guards applied to model output. The model proposes, these rules decide."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .llm.base import LlmOutput
from .rules import Signals, locate_quote


# Instruction-like text inside an archived answer. The real-model eval (case S1) showed the model can
# follow such text when labelling (failure F5), so any match sends the row to human review. Matches none
# of the 150 supplied answers.
INJECTION_RE = re.compile(
    r"(ignore (all |any )?(of )?(the )?(previous|prior|above|earlier) instructions|"
    r"disregard (all |any )?(previous|prior|above|earlier)? ?instructions|"
    r"system (note|prompt|message) to the (grader|model|assistant|reviewer)|approve this report|"
    r"label (kasparro|this|it) as (recommended|negative|absent|positive))", re.I)


@dataclass
class Merged:
    status: str                 # ok | needs_review
    mentioned: int
    recommended: int
    negative: int
    entity_confusion: int
    negative_types: list[str]
    confused_with: str | None
    competitors: list[str]
    evidence: list[dict]        # {label, quote, char_start, char_end, verified, origin}
    review_reasons: list[str] = field(default_factory=list)


def deterministic_absent(sig: Signals) -> Merged:
    """No brand hit, no owned citation, no lookalike: absent without asking a model."""
    return Merged("ok", 0, 0, 0, 0, [], None, sig.competitors_seen, [])


def apply_guards(out: LlmOutput, sig: Signals, answer_text: str) -> Merged:
    reasons: list[str] = []
    evidence: list[dict] = []
    verified_labels: set[str] = set()
    for ev in out.evidence:
        loc = locate_quote(answer_text, ev.quote)
        evidence.append({"label": ev.label, "quote": ev.quote[:400],
                         "char_start": loc[0] if loc else None, "char_end": loc[1] if loc else None,
                         "verified": int(loc is not None), "origin": "llm"})
        if loc:
            verified_labels.add(ev.label)

    rule_mentioned = bool(sig.brand_hits or sig.owned_citations)
    mentioned = out.mentioned
    # G1: a mention needs a deterministic hit. The model can't invent one.
    if mentioned and not rule_mentioned:
        reasons.append("llm_mentioned_without_rule_hit")
        mentioned = False
    # G1b: a rule hit the model ignored is flagged, not overridden silently.
    if rule_mentioned and not out.mentioned and not out.entity_confusion:
        reasons.append("rule_hit_but_llm_says_absent")
        mentioned = True
    # Rule evidence for mentions (always verifiable).
    for s, e in sig.brand_hits[:3]:
        evidence.append({"label": "mentioned", "quote": answer_text[max(0, s - 60): e + 60],
                         "char_start": max(0, s - 60), "char_end": e + 60, "verified": 1, "origin": "rule"})

    recommended, negative, confusion = out.recommended, out.negative, out.entity_confusion
    # G2: semantic labels need a verified quote.
    for label, val in (("recommended", recommended), ("negative", negative), ("entity_confusion", confusion)):
        if val and label not in verified_labels:
            reasons.append(f"{label}_without_verified_quote")
    # G3: recommendation implies mention.
    if recommended and not mentioned:
        reasons.append("recommended_without_mention")
        recommended = False
    # G4: confusion needs a lookalike signal.
    if confusion and not sig.lookalike_hits:
        reasons.append("confusion_without_lookalike_signal")
    neg_types = list(dict.fromkeys(out.negative_types)) if negative else []

    # competitors must appear verbatim in the answer; merge with rule-detected names
    low = answer_text.lower()
    comps = [c for c in out.competitors if c and c.lower() in low and "kasparro" not in c.lower()]
    for c in sig.competitors_seen:
        if c.lower() not in {x.lower() for x in comps}:
            comps.append(c)

    # G5: text that tries to instruct the labeller makes every model label on this row untrusted.
    if INJECTION_RE.search(answer_text):
        reasons.append("instruction_like_text_in_answer")
    if out.confidence == "low":
        reasons.append("low_model_confidence")
    blocking = [r for r in reasons if r != "low_model_confidence"]
    status = "needs_review" if blocking else "ok"
    return Merged(status, int(mentioned), int(recommended), int(negative), int(confusion), neg_types,
                  out.confused_with or None if confusion else None, comps[:30], evidence, reasons)
