Recorded real-model outputs for `LLM_MODE=replay`, one JSON object per line, keyed by
sha256(prompt template version | response_id | input hash). Produce them with:

    LLM_MODE=local python -m kvis.cli analyse --record     # or live, with approved access

Empty here: no real-model run was available while building, so replay currently yields `replay_miss`
failures (shown as failures, never guessed). Commit the generated `classify_v1.<mode>.jsonl` to make
replay mode work keylessly, including on Vercel.
