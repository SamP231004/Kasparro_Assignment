# Kasparro AI-visibility analysis service

A backend plus a small web UI. It turns the 50 prompts and 150 archived answers (ChatGPT, Gemini, Google AI Mode,
captured 31 Jul 2026) into per-response labels, transparent scores, three evidence-backed diagnostics
and three prioritised remedies. A human edits and reviews the report, and only an approved, unchanged
version can be exported.

* **Stack:** Python 3.12/3.13, FastAPI, SQLite locally / **Neon Postgres** in production, plain-JS UI.
* **Deploy:** **Vercel**. The API runs as one Python function under `/api/*` and `public/` is the static UI.
* **Model step:** an LLM labels whether Kasparro is recommended, criticised or confused with another product.
  Modes: `stub` (keyless heuristic), `replay` (recorded real-model outputs, keyless), `local` (Ollama),
  `live` (Anthropic, only with approved access).
* **Shipped results:** Qwen2.5-7B-Instruct run with Ollama on a free Colab T4 GPU
  ([notebooks/record_replay_colab.ipynb](notebooks/record_replay_colab.ipynb)), recorded to `replay/`, and
  replayed into Neon. Stub outputs say `model_quality_verified: false`; local, live and recorded-replay
  outputs say `true`.

Related docs: [PLAN.md](PLAN.md) (design), [DECISION_NOTE.md](DECISION_NOTE.md) (one-page decisions),
[eval/report.md](eval/report.md) (evaluation), [out/analysis_output.json](out/analysis_output.json) (results).

---

## 1. Setup (about 3 minutes, no model download)

The supplied pack is **not in git**. After cloning, copy the extracted pack's contents (`data/`, `provenance/`,
`reference/`, `schemas/`, `fixtures/`, `tools/`, …) into the repo root. They are git-ignored, and the code
never modifies them.

```bash
py -3 tools/check_pack.py                 # optional: verify the pack (python3 on macOS/Linux)
py -3 -m venv .venv
.venv\Scripts\activate                    # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env                    # macOS/Linux: cp; then set ANALYST_TOKEN / REVIEWER_TOKEN
```

## 2. Initialise the database

```bash
python -m kvis.cli initdb                 # SQLite file kvis.db, or Neon if DATABASE_URL is set
```

The schema is in [kvis/schema.sql](kvis/schema.sql). It is portable SQL and runs unchanged on SQLite and
Postgres. The app also creates missing tables on startup.

## 3. Run

```bash
uvicorn api.index:app --port 8000
# UI:        http://127.0.0.1:8000/
# API docs:  http://127.0.0.1:8000/api/docs   (OpenAPI, generated)
# Health:    http://127.0.0.1:8000/api/health
```

To run without the server:
- `python -m kvis.cli import`
- `python -m kvis.cli analyse [--mode stub]`
- `python -m kvis.cli output --active-hours 6` writes `out/analysis_output.json`

## 4. Tests and evaluation

```bash
pytest -q                                 # 48 engineering tests (deterministic stubs, about 30 s)
python -m eval.run                        # one command: writes eval/report.md + eval/results.json
python scripts/demo_flow.py               # HTTP walk-through against a running server (see 5)
```

To run the same tests against Neon/Postgres, set `KVIS_TEST_DATABASE_URL=<a throwaway Neon branch>`.
Warning: this drops tables in that database.

## 5. Example requests (analyse > edit > submit > reject/approve > export)

```bash
B=http://127.0.0.1:8000/api
A="Authorization: Bearer $ANALYST_TOKEN"; R="Authorization: Bearer $REVIEWER_TOKEN"

curl -X POST $B/datasets -H "$A" -H 'content-type: application/json' -d '{"source":"pack"}'
#   201 {"dataset_id":"ds_…","reused":false,"counts":{…},"rejected_records":[]}   (re-run → 200 "reused":true)
curl -X POST $B/analyses -H "$A" -H 'content-type: application/json' -d '{"dataset_id":"ds_…","mode":"stub"}'
#   201 {"analysis_id":"an_…","status":"completed"|"partial",…}   partial → POST $B/analyses/an_…/continue
curl "$B/analyses/an_…?include=results" -H "$A"
curl -X POST $B/reports -H "$A" -H 'content-type: application/json' -d '{"analysis_id":"an_…"}'
curl -X PATCH $B/reports/rp_… -H "$A" -H 'content-type: application/json' -d '{"summary":"…"}'
curl -X POST $B/reports/rp_…/submit -H "$A"
curl -X POST $B/reports/rp_…/decision -H "$A" -H 'content-type: application/json' \
     -d '{"version_no":1,"decision":"approved","comment":"x"}'                      # 403 FORBIDDEN_ROLE
curl -X POST $B/reports/rp_…/decision -H "$R" -H 'content-type: application/json' \
     -d '{"version_no":1,"decision":"rejected","comment":"D2 needs inspected sources"}'
curl $B/reports/rp_…/export -H "$A"                                                # 409 EXPORT_REJECTED
curl -X PATCH $B/reports/rp_… -H "$A" -H 'content-type: application/json' -d '{"notes":"fixed"}'  # → v2 draft
curl -X POST $B/reports/rp_…/submit -H "$A"
curl -X POST $B/reports/rp_…/decision -H "$R" -H 'content-type: application/json' \
     -d '{"version_no":2,"decision":"approved","comment":"evidence checked"}'
curl $B/reports/rp_…/export -H "$A"                                                # 200, v2
curl -X PATCH $B/reports/rp_… -H "$A" -H 'content-type: application/json' -d '{"notes":"late"}'   # → v3 draft
curl $B/reports/rp_…/export -H "$A"                                                # 409 EXPORT_STALE
curl "$B/reports/rp_…/export?version_no=2" -H "$A"                                 # 200, "superseded":true
```

`scripts/demo_flow.py` runs exactly this sequence and prints PASS/FAIL per step. It also works against
a Vercel URL: `python scripts/demo_flow.py https://<app>.vercel.app/api`.

Errors always have the shape `{"error":{"code","message","details"}}`:

| Status | Meaning |
|---|---|
| 401 | missing or unknown token |
| 403 | wrong role |
| 404 | not found |
| 409 | state conflict (`INVALID_STATE`, `EXPORT_*`, `MODE_NOT_CONFIGURED`, `ANALYSIS_NOT_FINISHED`, `INTEGRITY_ERROR`) |
| 413 | body too large |
| 422 | validation failed |

## 6. Execution modes (keyless replay/stub and a real-model adapter)

| Mode | What runs | Switch to it |
|---|---|---|
| `stub` | Deterministic heuristic stand-in (keyless). Fixture-driven failure injection for tests. | `LLM_MODE=stub` (default) |
| `replay` | Recorded real-model outputs from `replay/classify_v1.*.jsonl`. A missing record gives `replay_miss`, never a guess. | `LLM_MODE=replay` |
| `local` | Ollama, OpenAI-compatible `/v1/chat/completions`, temperature 0, JSON mode. | `ollama pull qwen2.5:7b-instruct` (about 4.7 GB download), then `LLM_MODE=local python -m kvis.cli analyse --record` |
| `live` | Anthropic Messages API (`claude-opus-5-5`, structured JSON output, effort `low`, server-side refusal fallback), cost-tracked against `LIVE_BUDGET_USD`. | **Only with access approved by the hiring team**: set `ANTHROPIC_API_KEY`, then `LLM_MODE=live` |

* **Real-model eval:** `EVAL_MODE=local python -m eval.run`, or `EVAL_MODE=live`.
* **Recording for replay:** `--record` writes `replay/classify_v1.<mode>.jsonl`. After that, `replay` mode
  reproduces the run with no key, and Vercel can serve it.
* **How the shipped results were produced:** no local GPU was available, so `local` mode ran on a free Colab
  T4 using [notebooks/record_replay_colab.ipynb](notebooks/record_replay_colab.ipynb): Ollama with
  `qwen2.5:7b-instruct` at 8k context and temperature 0, 76 calls at $0. That produced
  `replay/classify_v1.local.jsonl` (75 records) and the real-model `eval/report.md`.
  `python -m kvis.cli analyse --mode replay` then reproduced the run against Neon with no model.
  The model prompt is [kvis/prompts/classify_v1.txt](kvis/prompts/classify_v1.txt).
* **Bounds:**
  * `LLM_TIMEOUT_S` per call.
  * `LLM_MAX_RETRIES=2`, for timeouts, connection errors, 429 and 5xx only.
  * One repair retry for malformed JSON; empty output gets no retry.
  * Call budget = responses × 3 × 2.
  * Output capped at 8,000 characters; input capped at 16,000 characters (never truncated, skipped with a reason instead).
  * Every attempt is a row in `llm_calls` with its `mode`.

## 7. Deploy to Vercel + Neon

1. **Neon:** create a project and copy the **pooled** connection string (`…-pooler…/neondb?sslmode=require`).
2. **Vercel:** import the repository (framework preset "Other"). [vercel.json](vercel.json) routes `/api/*` to
   [api/index.py](api/index.py), and `public/` is served as static files.
3. **Environment variables** (Production): `DATABASE_URL`, `ANALYST_TOKEN`, `REVIEWER_TOKEN`, `ANALYST_ACTOR`,
   `REVIEWER_ACTOR`, `LLM_MODE=replay` (the recordings ship in `replay/`), `ANALYSIS_TIME_BUDGET_S=40`,
   plus password login: `ANALYST_USERNAME`, `ANALYST_PASSWORD`, `REVIEWER_USERNAME`, `REVIEWER_PASSWORD`, and
   `DEMO_LOGIN=true` if the login page should offer one-click demo accounts (for sharing with reviewers).
4. **Deploy.** Then open `https://<app>.vercel.app`, paste the analyst token and import data:
   * **Upload** the three JSONL files from `data/` in the UI (about 2.4 MB, under Vercel's 4.5 MB body limit), or
   * **Import server pack**, which works only if `data/` was deployed. `.gitignore` excludes it to keep pack data
     out of public history. For a private repo, remove those lines, or deploy with `vercel --prod` from this folder.
5. **Long runs.** Analysis runs in time-budgeted batches within the function's `maxDuration` (60 s). The UI and
   `demo_flow.py` call `/continue` until done.
6. **No database configured.** Without `DATABASE_URL`, Vercel falls back to SQLite in `/tmp`, which is lost
   between instances, so it is for demo only.
7. **Secrets** live only in Vercel env vars or a local `.env`. Neither is committed.

## 8. What the system decides, and how

**Labels (per response; they may overlap).** The definitions are in the model prompt.
* `mentioned`: Kasparro named (`\bkasparro\b`) or `kasparro.com` cited. **The model cannot add a mention the
  rules did not find.**
* `recommended`: presented as suitable for the asker's need. A passing mention, "appears legitimate", or a
  comparison where another product wins is **not** a recommendation.
* `negative` + types: `capability_gap`, `trust_or_evidence_doubt`, `pricing_or_terms`, `competitor_preferred`.
* `entity_confusion`: the answer describes another product (Kaspr, Kasper, …) as if it were Kasparro.
* `absent` = `mentioned=0` with status `ok`. A failed analysis is **never** absent.
* Every model label needs a quote that code finds verbatim in `answer_text`; otherwise the row becomes
  `needs_review`. Evidence is stored with character offsets (`evidence_spans`).

**Position.** Set only from an explicit list or table naming at least 2 products, where the item *starts
with* the product name. Prose mentions get `position_basis: prose` and no rank.

**Competitors.** Names the model returns that appear verbatim in the answer, plus a seed list of known
AI-visibility vendors built from bold list items across all answers.

**Citations and deduplication.**
* Two counts are kept: `citation_count_occ` (every row, so a URL inline *and* in the sources panel counts twice)
  and `citation_count_unique` (distinct normalised URLs per response: lowercase host, no `www.`, no fragment,
  no `utm_*`/`srsltid`/`ref`/`gclid`/`fbclid`). Original URLs are kept.
* Each citation is classified as **owned** (`kasparro.com`), **third-party about Kasparro** (URL contains
  "kasparro"), or **lookalike** (kaspr.io, getkasper.ai, kaspersky…).
* Claim support is **unverified**. No cited page was opened.

**`answer_text` vs `answer_markdown`.** These are one response, never two observations. Offsets and
quotes refer to `answer_text`. `answer_markdown` is used only to parse list structure.

**Unknowns stay unknown.**
* `model_version` null (all AI Mode rows, 5 ChatGPT rows) is stored as NULL and shown as `"unknown"`.
* `force_web_search` null is kept as-is inside `settings_json` and never treated as false.
* Citation publication dates are always null and never filled in.

**Scoring (`scoring_v1`).** Details in [kvis/scoring.py](kvis/scoring.py) and DECISION_NOTE.md.

```
s = 0 if entity_confusion else 0.40·I + 0.35·R + 0.15·(I and not N) + 0.10·C      (per valid response)
Visibility Index = 100 · mean(s)   per segment (branded vs unbranded: never pooled) × engine × category
```

* **Denominator:** valid (`ok`) responses. failed, skipped and pending are reported and excluded.
* **needs_review:** gives `low`/`high` bounds (s=0 / s=1).
* **Low coverage:** below 80 % coverage the index is `null`.
* **Rates:** shown as k/n with a Wilson 95 % CI.
* **Paired comparisons:** engines are compared on the same prompts (`paired_engine_inclusion`).

**Prompt categories.** `cat_v1` is a hand-assigned, fixed mapping from the exact question text
([kvis/config/categories_v1.json](kvis/config/categories_v1.json)). Branded means the prompt names Kasparro (001–025).

**Duplicate imports (idempotent).**

| Case | Result |
|---|---|
| Identical dataset content | the existing dataset is returned, `200 "reused": true`, nothing written |
| Same response ID with the same content | reused and linked |
| Same response ID with different content | `DUPLICATE_ID_CONFLICT`; the stored copy is kept |
| Response ID repeated within one upload | `DUPLICATE_IN_UPLOAD` |
| Repeated `idempotency_key` on `/analyses` | the original analysis is returned |

## 9. Review and export rules

`draft → submitted → approved | rejected`

* **Identity:** identity and role come from the bearer token mapped in server config. A `role` or `actor`
  field in a request body is rejected (422).
* **Login:** `POST /api/auth/login {username, password}` exchanges credentials configured in env for that identity's
  token; the caller cannot pick a role. With `DEMO_LOGIN=true`, `GET /api/auth/demo` lists the demo credentials
  so the login page can offer one-click sign-in. That is a demo convenience: anyone with the URL can then sign in,
  so turn it off (or change the passwords) for anything beyond a reviewer demo.
* **Who does what:** the analyst imports, analyses, edits and submits. The reviewer approves or rejects
  a *named submitted version* with a required comment, once. A submitter cannot review their own version.
* **Freezing:** submit stores a SHA-256 of the content and freezes it.
* **Editing after review:** editing a submitted, approved or rejected version creates draft v(n+1). Old
  versions are never modified.
* **Export without `version_no`:** requires the latest version to be approved, with an unchanged hash.
  Otherwise it returns `409 EXPORT_NOT_APPROVED`, `EXPORT_REJECTED`, `EXPORT_STALE` or `INTEGRITY_ERROR`.
* **Export with `?version_no=N`:** exports that immutable approved version, labelled `superseded: true`.
* **Logging:** every action and denial is written to `audit_log` (`GET /api/audit`).
* **Overdue reviews:** flagged after `REVIEW_SLA_S` and never auto-approved.

**Future work, not implemented:**
* Approval expiry: for example, approvals expire after 30 days or when scoring or rules versions change.
* Concurrent edits: optimistic locking via `If-Match: <content_sha256>`, and a review lock per version.

## 10. Repository map

| Path | Purpose |
|---|---|
| `api/index.py` | Vercel/ASGI entry; mounts the API at `/api`, serves `public/` locally |
| `kvis/api.py` | routes, request models (`extra="forbid"`), error handlers, body limit |
| `kvis/ingest.py` | contract validation, cross-file checks, idempotent import |
| `kvis/rules.py` | deterministic signals: brand/lookalike match, URL normalisation, competitors, position |
| `kvis/llm/` | adapters (`stub`, `replay`, `ollama`, `anthropic_live`), bounded traced `classifier` |
| `kvis/merge.py` | guards applied to model output |
| `kvis/pipeline.py` | analysis runs, batching and resume, per-row isolation, finalisation |
| `kvis/scoring.py` | pure scoring functions |
| `kvis/report_builder.py` | diagnostics and remedies computed from stored labels and citations |
| `kvis/review.py` | versions, decisions, export gate |
| `eval/` | gold set (`gold/v1/cases.json`), baseline, grader, runner, report |
| `tests/` | invalid input, duplicates, timeouts/malformed output, roles, rejection, edit-after-approval, scoring, rules |
| `kvis/config/stub_scenarios.json` | the controlled fixture for injected failures (adapted from `fixtures/failure_scenarios.json`) |

## 11. Time log and AI assistance

* **Active time:** fill in the actual figure here and in `python -m kvis.cli output --active-hours <h>`.
* **AI assistance:** built with an AI coding assistant (Claude Code). Code, tests and the eval were run and
  checked locally (48 tests pass; the demo flow passes over HTTP, also against Neon).
* **Gold labels:** drafted with the assistant from the archived text and **must be checked by the candidate**
  (`eval/gold/v1/cases.json → reviewed_by`).
* **Neon:** the Postgres path was exercised against Neon by the CLI (import, idempotent re-import, analysis)
  and by the full HTTP demo flow. The pytest suite itself ran on SQLite; `KVIS_TEST_DATABASE_URL=… pytest`
  runs it on a throwaway Neon branch.

## 12. Requirement checklist

| Brief requirement | Where |
|---|---|
| 150 responses each with a result, failure or skip reason | `response_results.status`; tests `test_every_response_accounted_for` |
| absent / mentioned / recommended / negative (overlap allowed), competitors, position, citations | `kvis/merge.py`, `kvis/rules.py` |
| transparent score, components, weights, uncertainty; failures not scored 0 | `kvis/scoring.py`, `tests/test_scoring.py` |
| persist raw inputs, results, report versions, decisions | `kvis/schema.sql` |
| `/datasets`, `/analyses`, `/analyses/{id}`, `PATCH /reports/{id}`, `/submit`, `/decision`, `/export`, health, docs | `kvis/api.py`, `/api/docs` |
| bounded timeouts/retries/calls/output; malformed/empty handling | `kvis/llm/classifier.py`, `tests/test_llm_failures.py` |
| traces labelled live/local/replay/stub; `.env.example` | `llm_calls.mode`, `.env.example` |
| untrusted text cannot change authority | prompt delimiting, schema-only output, guards, token-only identity; eval case S1 |
| duplicate import handling | `kvis/ingest.py`, `tests/test_ingest.py` |
| analyst/reviewer from config; wrong role, rejection, edit-after-approval | `kvis/auth.py`, `kvis/review.py`, `tests/test_review_flow.py` |
| ≥8 labelled real responses + 2 edge cases, dev/test split | `eval/gold/v1/cases.json` (12 + 2) |
| P/R per label, baseline comparison, score verification, unsupported-claim case | `eval/grader.py`, `eval/report.md` |
| failure → diagnosis → change → regression | `eval/report.md` (F1–F5), `DECISION_NOTE.md`, `tests/test_rules.py` |
| scores, coverage, 3 diagnostics, 3 remedies (JSON) | `out/analysis_output.json`, report export |
| decision note | `DECISION_NOTE.md` |
