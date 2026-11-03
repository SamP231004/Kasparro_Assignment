"""Adapter contract shared by stub, replay, local (Ollama) and live (Anthropic) modes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

NegType = Literal["capability_gap", "trust_or_evidence_doubt", "pricing_or_terms", "competitor_preferred"]
Label = Literal["mentioned", "recommended", "negative", "entity_confusion"]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Label
    quote: str = Field(min_length=1, max_length=400)


class LlmOutput(BaseModel):
    """Validated model output. Anything outside this schema is a malformed result."""
    model_config = ConfigDict(extra="forbid")
    mentioned: bool
    recommended: bool
    negative: bool
    negative_types: list[NegType] = Field(default_factory=list, max_length=4)
    entity_confusion: bool
    confused_with: str = Field(default="", max_length=80)
    competitors: list[str] = Field(default_factory=list, max_length=30)
    evidence: list[Evidence] = Field(default_factory=list, max_length=12)
    confidence: Literal["high", "medium", "low"]


# JSON schema handed to providers that support constrained output (all fields required, no extras).
OUTPUT_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["mentioned", "recommended", "negative", "negative_types", "entity_confusion",
                 "confused_with", "competitors", "evidence", "confidence"],
    "properties": {
        "mentioned": {"type": "boolean"},
        "recommended": {"type": "boolean"},
        "negative": {"type": "boolean"},
        "negative_types": {"type": "array", "items": {"type": "string", "enum": list(NegType.__args__)}},
        "entity_confusion": {"type": "boolean"},
        "confused_with": {"type": "string"},
        "competitors": {"type": "array", "items": {"type": "string"}},
        "evidence": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["label", "quote"],
            "properties": {"label": {"type": "string", "enum": list(Label.__args__)},
                           "quote": {"type": "string"}}}},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
}


@dataclass
class LlmRequest:
    response_id: str
    attempt: int
    system: str
    user: str
    input_sha256: str
    # read-only context for the stub; real adapters ignore it
    stub_context: dict


@dataclass
class LlmResult:
    text: str
    model_id: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


class LlmError(Exception):
    """code: timeout | error | replay_miss | refusal. retryable decides the bounded retry loop."""

    def __init__(self, code: str, message: str, retryable: bool):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class Adapter(Protocol):
    mode: str
    model_id: str

    def complete(self, req: LlmRequest, timeout_s: float, max_output_tokens: int) -> LlmResult: ...
