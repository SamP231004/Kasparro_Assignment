"""Bounded, traced classification call: retries, timeouts, output validation, call budget."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass

from pydantic import ValidationError

from .. import PROMPT_TEMPLATE_VERSION
from ..config import PKG, Settings
from ..db import DB, new_id, now_iso
from .anthropic_live import AnthropicAdapter
from .base import Adapter, LlmError, LlmOutput, LlmRequest
from .ollama import OllamaAdapter
from .replay import ReplayAdapter, append_record
from .stub import StubAdapter

# Line endings normalised so replay keys (hash of the exact prompt) match across Windows/Linux checkouts.
SYSTEM_PROMPT = (PKG / "prompts" / f"{PROMPT_TEMPLATE_VERSION}.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
BACKOFF_S = (0.0, 1.0, 2.0, 4.0)
QUOTE_MAX = 400  # matches Evidence.quote max_length


class ModeUnavailable(Exception):
    pass


def make_adapter(mode: str, settings: Settings) -> Adapter:
    if mode == "stub":
        return StubAdapter(settings.stub_scenarios_path)
    if mode == "replay":
        return ReplayAdapter(settings.replay_dir, PROMPT_TEMPLATE_VERSION)
    if mode == "local":
        return OllamaAdapter(settings.ollama_base_url, settings.ollama_model)
    if mode == "live":
        if not settings.anthropic_api_key_present:
            raise ModeUnavailable("live mode needs ANTHROPIC_API_KEY (only with access approved by the hiring team)")
        return AnthropicAdapter(settings.anthropic_model)
    raise ModeUnavailable(f"unknown mode '{mode}'")


def build_user_message(prompt_text: str, answer_text: str, rule_hits: dict) -> str:
    return (f"<question>{prompt_text}</question>\n"
            f"<rule_hits>{json.dumps(rule_hits, ensure_ascii=False)}</rule_hits>\n"
            f"<answer>\n{answer_text}\n</answer>")


@dataclass
class CallOutcome:
    output: LlmOutput | None
    failure_code: str | None
    failure_detail: str | None
    raw_text: str | None
    calls: int
    cost_usd: float


class Budget:
    def __init__(self, max_calls: int, max_cost_usd: float, used_calls: int = 0, used_cost: float = 0.0):
        self.max_calls, self.max_cost = max_calls, max_cost_usd
        self.calls, self.cost = used_calls, used_cost

    def allow(self) -> bool:
        return self.calls < self.max_calls and self.cost < self.max_cost


def _parse(text: str, max_chars: int) -> tuple[LlmOutput | None, str | None, str | None]:
    if text is None or not text.strip():
        return None, "empty_output", "model returned no content"
    if len(text) > max_chars:
        return None, "malformed_output", f"output exceeds {max_chars} chars"
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(t)
    except json.JSONDecodeError as exc:
        return None, "malformed_output", f"invalid JSON: {exc.msg}"
    # An over-long evidence quote is trimmed to the schema limit instead of failing the whole answer:
    # a prefix of a verbatim quote is still verbatim and is still checked against the text (failure F3).
    if isinstance(data, dict) and isinstance(data.get("evidence"), list):
        for e in data["evidence"]:
            if isinstance(e, dict) and isinstance(e.get("quote"), str) and len(e["quote"]) > QUOTE_MAX:
                e["quote"] = e["quote"][:QUOTE_MAX]
    try:
        return LlmOutput.model_validate(data), None, None
    except ValidationError as exc:
        return None, "malformed_output", f"schema violation: {exc.errors()[0]['msg']} at {exc.errors()[0]['loc']}"


def classify(db: DB, settings: Settings, adapter: Adapter, budget: Budget, *, analysis_id: str,
             response_id: str, prompt_text: str, answer_text: str, rule_hits: dict, stub_context: dict,
             record_replay: bool = False) -> CallOutcome:
    if len(answer_text) > settings.max_input_chars:  # never silently truncate
        return CallOutcome(None, "input_too_large", f"{len(answer_text)} chars > {settings.max_input_chars}",
                           None, 0, 0.0)
    user = build_user_message(prompt_text, answer_text, rule_hits)
    input_sha = hashlib.sha256((SYSTEM_PROMPT + user).encode()).hexdigest()
    attempts = 1 + max(0, settings.llm_max_retries)
    repaired = False
    calls, cost = 0, 0.0
    last_code, last_detail, raw = "error", "no attempt made", None
    attempt = 0
    while attempt < attempts:
        attempt += 1
        if not budget.allow():
            return CallOutcome(None, "budget_exceeded", f"calls={budget.calls} cost=${budget.cost:.4f}", raw, calls, cost)
        time.sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)] if adapter.mode in ("local", "live") else 0)
        req = LlmRequest(response_id, attempt, SYSTEM_PROMPT, user, input_sha, stub_context)
        t0 = time.monotonic()
        outcome, err, res = "ok", None, None
        try:
            res = adapter.complete(req, settings.llm_timeout_s, settings.llm_max_output_tokens)
        except LlmError as exc:
            outcome, err = exc.code, str(exc)[:300]
            budget.calls += 1
            calls += 1
            _trace(db, analysis_id, response_id, attempt, adapter, input_sha, t0, None, outcome, err)
            last_code, last_detail = exc.code, err
            if exc.retryable:
                continue
            return CallOutcome(None, exc.code, err, None, calls, cost)
        budget.calls += 1
        budget.cost += res.cost_usd or 0.0
        calls += 1
        cost += res.cost_usd or 0.0
        raw = (res.text or "")[:2000]
        parsed, code, detail = _parse(res.text, settings.max_raw_output_chars)
        _trace(db, analysis_id, response_id, attempt, adapter, input_sha, t0, res, code or "ok", detail)
        if parsed is not None:
            if record_replay and adapter.mode in ("local", "live"):
                append_record(settings.replay_dir, PROMPT_TEMPLATE_VERSION, req, res, adapter.mode)
            return CallOutcome(parsed, None, None, raw, calls, cost)
        last_code, last_detail = code, detail
        if code == "malformed_output" and not repaired:
            repaired = True  # exactly one repair retry, carrying the validation error
            user = user + f"\n\nYour previous reply was rejected ({detail}). Reply with the JSON object only."
            continue
        break  # empty output, or malformed twice: fail, never invent a result
    return CallOutcome(None, last_code, last_detail, raw, calls, cost)


def _trace(db: DB, analysis_id: str, response_id: str, attempt: int, adapter: Adapter, input_sha: str,
           t0: float, res, outcome: str, err: str | None) -> None:
    db.execute(
        "INSERT INTO llm_calls (call_id, analysis_id, response_id, attempt, mode, model_id, prompt_sha256, "
        "latency_ms, input_tokens, output_tokens, cost_usd, outcome, error, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (new_id("call"), analysis_id, response_id, attempt, adapter.mode, getattr(res, "model_id", None) or adapter.model_id,
         input_sha, int((time.monotonic() - t0) * 1000), getattr(res, "input_tokens", None),
         getattr(res, "output_tokens", None), getattr(res, "cost_usd", None), outcome, err, now_iso()))
