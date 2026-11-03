"""Local model via Ollama's OpenAI-compatible chat endpoint (mode="local")."""
from __future__ import annotations

import httpx

from .base import LlmError, LlmRequest, LlmResult


class OllamaAdapter:
    mode = "local"

    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model_id = model

    def complete(self, req: LlmRequest, timeout_s: float, max_output_tokens: int) -> LlmResult:
        body = {
            "model": self.model_id,
            "temperature": 0,
            "max_tokens": max_output_tokens,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
        }
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=timeout_s)
        except httpx.TimeoutException as exc:
            raise LlmError("timeout", str(exc), retryable=True) from exc
        except httpx.HTTPError as exc:
            raise LlmError("error", f"connection: {exc}", retryable=True) from exc
        if r.status_code >= 500 or r.status_code == 429:
            raise LlmError("error", f"HTTP {r.status_code}", retryable=True)
        if r.status_code >= 400:
            raise LlmError("error", f"HTTP {r.status_code}: {r.text[:200]}", retryable=False)
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            text = ""
        usage = data.get("usage") or {}
        return LlmResult(text=text, model_id=self.model_id, input_tokens=usage.get("prompt_tokens"),
                         output_tokens=usage.get("completion_tokens"), cost_usd=0.0)
