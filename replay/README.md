# 🔁 Recorded model outputs

`classify_v1.local.jsonl` holds **75 real model outputs** from Qwen2.5-7B-Instruct, run with Ollama on a Google Colab T4 GPU
(temperature 0, 8k context). One line per response that needed the model step; the other 75 responses are decided by rules alone.

| Field | Meaning |
|---|---|
| `key` | sha256 of prompt-template version, response ID and the exact model input |
| `response_id` | The archived response |
| `model_id` | `kvis-qwen2.5-7b` |
| `recorded_from_mode` | `local` |
| `text` | The raw model output (validated and guarded again on every replay) |
| `input_tokens` / `output_tokens` | Token usage reported by Ollama |

`LLM_MODE=replay` serves these without any model or key. If the prompt or the rules change, the key no longer matches and
the response fails as `replay_miss` rather than reusing a stale answer.

To record again: `LLM_MODE=local python -m kvis.cli analyse --record` (see [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md#-real-model-run-on-google-colab)).
