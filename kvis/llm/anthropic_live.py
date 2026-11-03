"""Hosted model via the Anthropic Messages API (mode="live").

Only for access provided or approved by the hiring team. Uses structured outputs so the reply is
constrained to OUTPUT_JSON_SCHEMA; our own validator still checks it. SDK retries are disabled so the
classifier's bounded retry loop records every attempt.
"""
from __future__ import annotations

from .base import OUTPUT_JSON_SCHEMA, LlmError, LlmRequest, LlmResult

# USD per million tokens (input, output) for cost tracking against LIVE_BUDGET_USD.
PRICING = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}


class AnthropicAdapter:
    mode = "live"

    def __init__(self, model: str):
        import anthropic  # lazy: not needed for stub/replay/local

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=0)
        self.model_id = model

    def complete(self, req: LlmRequest, timeout_s: float, max_output_tokens: int) -> LlmResult:
        a = self._anthropic
        try:
            msg = self.client.with_options(timeout=timeout_s).beta.messages.create(
                model=self.model_id,
                max_tokens=max_output_tokens,
                system=req.system,
                messages=[{"role": "user", "content": req.user}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": OUTPUT_JSON_SCHEMA}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.APITimeoutError as exc:
            raise LlmError("timeout", str(exc), retryable=True) from exc
        except a.RateLimitError as exc:
            raise LlmError("error", f"rate limited: {exc}", retryable=True) from exc
        except a.APIStatusError as exc:
            raise LlmError("error", f"HTTP {exc.status_code}", retryable=exc.status_code >= 500) from exc
        except a.APIConnectionError as exc:
            raise LlmError("error", f"connection: {exc}", retryable=True) from exc
        if msg.stop_reason == "refusal":
            raise LlmError("refusal", "model declined the request", retryable=False)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        pin, pout = PRICING.get(self.model_id, (0.0, 0.0))
        it, ot = msg.usage.input_tokens, msg.usage.output_tokens
        return LlmResult(text=text, model_id=msg.model or self.model_id, input_tokens=it, output_tokens=ot,
                         cost_usd=(it * pin + ot * pout) / 1_000_000)
