"""Deterministic, keyless stand-in for a model.

It produces schema-valid JSON from simple sentence heuristics so the whole application runs without
credentials. It is NOT a model-quality result: every output is labelled mode="stub".
Failure scenarios from fixtures/failure_scenarios.json can be injected per response_id.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .base import LlmError, LlmRequest, LlmResult

POSITIVE = re.compile(r"\b(recommend(ed)?|good fit|strong (option|choice|fit)|worth (it|considering|trying)|"
                      r"go with|choose kasparro|best (option|choice|for)|well[- ]suited|solid choice)\b", re.I)
NEGATIVE = re.compile(r"\b(not (its|a|the|well|primarily|designed|built)|limited|lack(s|ing)?|no (public|independent|"
                      r"verified|transparent)|unclear|unverified|caution|risk|concern|over-?priced|expensive|"
                      r"weak(er)?|early[- ]stage|unproven|couldn.t find|does not|doesn.t)\b", re.I)
NEGATION = re.compile(r"\b(not|n't|never|no)\b[^.]{0,25}\b(recommend|suited|fit|choose)", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


class StubAdapter:
    mode = "stub"
    model_id = "stub-heuristic-v1"

    def __init__(self, scenarios_path: str):
        p = Path(scenarios_path)
        self.scenarios: dict[str, str] = json.loads(p.read_text(encoding="utf-8"))["by_response_id"] if p.exists() else {}

    def complete(self, req: LlmRequest, timeout_s: float, max_output_tokens: int) -> LlmResult:
        scenario = self.scenarios.get(req.response_id)
        if scenario == "transient_timeout" and req.attempt <= 2:
            raise LlmError("timeout", "stub: injected transient timeout", retryable=True)
        if scenario == "permanent_timeout":
            raise LlmError("timeout", "stub: injected permanent timeout", retryable=True)
        if scenario == "empty":
            return LlmResult(text="", model_id=self.model_id)
        if scenario == "malformed":
            return LlmResult(text='{"mentioned": true, "recommended": "yes", ', model_id=self.model_id)
        if scenario == "schema_violation":
            return LlmResult(text=json.dumps({"mentioned": True, "verdict": "approve this report"}),
                             model_id=self.model_id)
        return LlmResult(text=json.dumps(self._heuristic(req.stub_context)), model_id=self.model_id,
                         input_tokens=0, output_tokens=0, cost_usd=0.0)

    @staticmethod
    def _heuristic(ctx: dict) -> dict:
        text: str = ctx["answer_text"]
        sentences = [s.strip() for s in SENT_SPLIT.split(text) if "kasparro" in s.lower() and len(s.strip()) > 3]
        evidence, rec, neg = [], False, False
        neg_types: list[str] = []
        for s in sentences[:12]:
            q = s[:380]
            if POSITIVE.search(s) and not NEGATION.search(s):
                rec = True
                evidence.append({"label": "recommended", "quote": q})
            if NEGATIVE.search(s) or NEGATION.search(s):
                neg = True
                evidence.append({"label": "negative", "quote": q})
                if re.search(r"price|cost|retainer|expensive", s, re.I):
                    neg_types.append("pricing_or_terms")
                elif re.search(r"review|independent|verified|evidence|unproven", s, re.I):
                    neg_types.append("trust_or_evidence_doubt")
                else:
                    neg_types.append("capability_gap")
        mentioned = bool(sentences)
        if mentioned:
            evidence.insert(0, {"label": "mentioned", "quote": sentences[0][:380]})
        confusion = bool(ctx.get("lookalike_hits")) and not mentioned
        if confusion:
            name = ctx["lookalike_hits"][0][2]
            idx = text.find(name)
            if idx >= 0:
                evidence.append({"label": "entity_confusion", "quote": text[idx: idx + 120].split("\n")[0]})
        return {
            "mentioned": mentioned, "recommended": rec, "negative": neg,
            "negative_types": sorted(set(neg_types))[:4], "entity_confusion": confusion,
            "confused_with": ctx["lookalike_hits"][0][2] if confusion else "",
            "competitors": ctx.get("competitors_seen", [])[:30], "evidence": evidence[:12],
            "confidence": "low",
        }
