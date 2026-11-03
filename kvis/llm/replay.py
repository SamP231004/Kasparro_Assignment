"""Replay recorded real-model outputs. A missing record is a failure (replay_miss), never a guess."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .base import LlmError, LlmRequest, LlmResult


def replay_key(template_version: str, response_id: str, input_sha256: str) -> str:
    return hashlib.sha256(f"{template_version}|{response_id}|{input_sha256}".encode()).hexdigest()


class ReplayAdapter:
    mode = "replay"

    def __init__(self, replay_dir: str, template_version: str):
        self.template_version = template_version
        self.records: dict[str, dict] = {}
        for f in sorted(Path(replay_dir).glob(f"{template_version}*.jsonl")):
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.records[rec["key"]] = rec
        models = sorted({r["model_id"] for r in self.records.values()})
        self.model_id = "replay:" + ("+".join(models) if models else "empty")

    def complete(self, req: LlmRequest, timeout_s: float, max_output_tokens: int) -> LlmResult:
        rec = self.records.get(replay_key(self.template_version, req.response_id, req.input_sha256))
        if rec is None:
            raise LlmError("replay_miss", "no recorded output for this response/prompt version", retryable=False)
        return LlmResult(text=rec["text"], model_id=f"replay:{rec['model_id']}",
                         input_tokens=rec.get("input_tokens"), output_tokens=rec.get("output_tokens"), cost_usd=0.0)


def append_record(replay_dir: str, template_version: str, req: LlmRequest, res: LlmResult, source_mode: str) -> None:
    path = Path(replay_dir) / f"{template_version}.{source_mode}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"key": replay_key(template_version, req.response_id, req.input_sha256), "response_id": req.response_id,
           "model_id": res.model_id, "recorded_from_mode": source_mode, "text": res.text,
           "input_tokens": res.input_tokens, "output_tokens": res.output_tokens,
           "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
