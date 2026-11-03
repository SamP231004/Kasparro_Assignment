# Kasparro AI-Visibility Analysis Service: Implementation Plan

> Status: implemented. See README.md for commands and DECISION_NOTE.md for the decisions.
> Deployment target: **Vercel** (Python serverless function + static frontend) with **Neon Postgres**.
> Local and test runs use SQLite, so no account is needed to reproduce anything.

## 1. Summary

A FastAPI backend imports the 50 prompts, 150 archived answers (ChatGPT, Gemini, Google AI Mode,
captured 31 Jul 2026) and 2,439 citation rows. It validates them against the pack contract, keeps
original IDs and nulls, and classifies every answer for Kasparro **absent / mentioned / recommended /
negative / entity-confused**. Deterministic rules handle entity matching, lookalike names
(Kaspr, Kasper), the citation join and list position. One LLM step does the semantic judgement; every
label must be backed by a verbatim quote that code locates in the answer. A deterministic merge applies
guards so the model cannot invent mentions. Scores are reported separately for branded and unbranded
prompts as k/n with coverage, and failed analyses are excluded from denominators and listed. Reports go
through a frozen, hash-bound review: the analyst token drafts and submits, the reviewer token approves
or rejects, and export works only for an approved, unchanged version. The LLM adapter has four
execution modes (`stub`, `replay`, `local`, `live`), and every trace row records which one ran.

## 2. Pre-build findings that shaped the design

| Finding | Evidence | Design consequence |
|---|---|---|
| Kasparro absent from all 75 unbranded answers | regex over `answer_text`, prompts 026-050 | Never pool branded and unbranded into one score |
| Gemini answered **Kaspr** (a different product) for branded prompts 014, 022, 025 | responses `5beb2a32…`, `8e7809fd…`, `136b8240…` | `entity_confusion` label + lookalike detector |
| ChatGPT 003 cites `getkasper.ai` while describing Kasparro | `0f217f49…` | Owned citation = domain match only, never title |
| Mention ≠ recommendation ("I would lean toward Profound over Kasparro") | `0f217f49…` | `competitor_preferred` negative type; quotes required |
| AI Mode returns about 1.7× more citations | citations.jsonl | Citation components are per-engine rates, not raw counts |
| `model_version` null for 55 rows; `force_web_search` null for 100 | responses.jsonl | Stored as NULL and displayed as "unknown" |

## 3. Architecture

```
 public/ (static UI) ──fetch /api/*──►  api/index.py  (Vercel entry, mounts kvis app at /api)
                                            │
                     kvis/api.py routes ── kvis/auth.py (Bearer token → identity from env)
                       │        │        │
              kvis/ingest   kvis/pipeline   kvis/review (state machine, export)
                               │
          kvis/rules  kvis/llm/{stub,replay,ollama,anthropic_live}  kvis/scoring  kvis/report_builder
                               │
                      kvis/db.py  (SQLite locally / Neon Postgres via DATABASE_URL)
```

* **Serverless-friendly analysis.** `POST /analyses` processes responses until a time budget runs
  out (`ANALYSIS_TIME_BUDGET_S`, default 45 s). Unprocessed rows stay `pending` and the status is
  `partial`. `POST /analyses/{id}/continue` resumes the run. The UI and CLI loop until it finishes.
  This is a bounded synchronous flow with no background workers, which works on Vercel functions.
* **Portable SQL.** All IDs are application-generated TEXT; booleans are INTEGER; JSON is TEXT;
  timestamps are ISO-8601 TEXT. `?` placeholders are translated to `%s` for psycopg.

## 4. Data model

Tables: `datasets`, `prompts`, `responses`, `citations`, `provider_payloads`, `analysis_runs`,
`response_results`, `evidence_spans`, `llm_calls`, `reports`, `report_versions`,
`review_decisions`, `exports`, `audit_log`. The full DDL is in `kvis/schema.sql`. Key constraints:

* `responses.response_id` PK + `UNIQUE(prompt_id, engine)`; `record_sha256` per row.
* `datasets.content_sha256` UNIQUE, so a re-import of identical content is reused.
* `analysis_runs.idempotency_key` UNIQUE.
* `report_versions UNIQUE(report_id, version_no)`; `review_decisions.version_id` UNIQUE (one decision per version).
* "Stale" is computed (a newer version exists), never stored.

## 5. Analysis pipeline (per response)

1. `rules.signals()`: `\bkasparro\b` hits with offsets, lookalikes (`\bKaspr\b`, `Kasper`,
   `getkasper.ai`, `Kasparov`), owned citations (domain is or ends in `kasparro.com`), competitor
   seed-list hits, ordered lists and table rows (for position).
2. Short-circuit: no Kasparro hit, no owned citation and no lookalike means `absent`, decided
   deterministically with no LLM call.
3. LLM classify (`kvis/prompts/classify_v1.txt`): strict JSON schema with labels, negative types,
   competitors, evidence quotes and confidence. The answer is wrapped in `<answer>` and treated as data.
4. Validation: pydantic `extra="forbid"`. Empty → `empty_output`; bad JSON or schema → `malformed_output`
   (one repair retry); timeout → bounded retries → `timeout`.
5. Guards (`kvis/merge.py`): mentioned requires a rule hit or owned citation; every quote is located
   verbatim (whitespace-normalised) and unverified quotes downgrade to `needs_review`; recommended
   without mentioned → `needs_review`; position is set by deterministic code only.
6. Citations: occurrences vs unique normalised URLs (lowercase host, strip fragment and
   `utm_*`/`srsltid`/`ref`); original URL kept. Claim support stays `unverified` unless a human
   records an inspection.

Categories (`kvis/config/categories_v1.json`) are a hand-assigned, fixed mapping from the question text.

## 6. Scoring (`scoring_v1`)

Per valid response, with components I (mentioned), R (recommended), N (negative), C (owned citation)
and X (entity confusion):

```
s = 0                                         if X
s = 0.40·I + 0.35·R + 0.15·(I ∧ ¬N) + 0.10·C  otherwise
Visibility Index = 100 · mean(s)   per segment (branded / unbranded) × engine × category
```

* Denominator = valid (`ok`) responses; failed, skipped and needs_review are reported, never zeroed.
* Coverage = valid / eligible; below 0.8 the index is `null` (`insufficient_coverage`).
* Bounds: `needs_review` items count as s=0 (low) and s=1 (high).
* Rates are given as k/n with Wilson 95 % CI.

## 7. API (mounted under `/api` on Vercel and locally)

| Method & path | Role | Notes |
|---|---|---|
| `GET /api/health` | none | db, mode, versions |
| `POST /api/datasets` | analyst | `{"source":"pack"}` (server-side pack) or `{"prompts":[…],"responses":[…],"citations":[…]}` |
| `GET /api/datasets/{id}` | any | counts, rejected records |
| `POST /api/analyses` | analyst | `{dataset_id, mode?, response_ids?, idempotency_key?}` |
| `POST /api/analyses/{id}/continue` | analyst | resume a time-budgeted run |
| `GET /api/analyses/{id}` | any | status, counts, scores, failures; `?include=results` |
| `POST /api/reports` | analyst | create v1 draft from an analysis |
| `GET /api/reports/{id}` | any | all versions + decisions |
| `PATCH /api/reports/{id}` | analyst | edit draft in place, or fork a new draft from submitted/approved/rejected |
| `POST /api/reports/{id}/submit` | analyst | freeze + hash |
| `POST /api/reports/{id}/decision` | reviewer | `{version_no, decision, comment}` |
| `GET /api/reports/{id}/export[?version_no=N]` | analyst/reviewer | approved and hash-matched only |

Errors: `{"error":{"code","message","details"}}` with 400/401/403/404/409/422.

## 8. Review state machine

`draft → submitted → approved | rejected`. PATCH on submitted, approved or rejected creates draft
v(n+1); old versions are immutable. Export without `version_no` requires the **latest** version to be
approved, otherwise `EXPORT_NOT_APPROVED` / `EXPORT_REJECTED` / `EXPORT_STALE`. Export with
`version_no` serves that exact approved version, labelled `superseded` if newer ones exist. A review
never auto-approves. Expiry and concurrency control are future work.

## 9. Evaluation

`python -m eval.run` writes `eval/report.md` and `eval/results.json`.

* Gold: 12 real responses (5 dev / 7 test across all engines and both segments) + 2 synthetic
  (prompt injection; negated recommendation + lookalike).
* Systems: regex baseline vs pipeline (current mode). Per-label P/R/F1 per split, competitor
  Jaccard, position exact match, evidence-support check, diagnostics-support check with a planted
  unsupported claim, and deterministic score maths.
* Failure → fix → regression: the v0 rules treated the Kaspr answers as clean absences; the
  lookalike detector + `entity_confusion` fixed this; the regression test is in `tests/test_rules.py`.

## 10. Execution modes

| Mode | Behaviour |
|---|---|
| `stub` | deterministic heuristic "model", keyless; fixture-driven failure injection |
| `replay` | reads recorded real outputs from `replay/*.jsonl`; a missing key gives `replay_miss` |
| `local` | Ollama OpenAI-compatible endpoint (`--record` writes replay) |
| `live` | Anthropic Messages API (`claude-opus-5-5`, structured outputs, effort low), only with an approved key; budget-capped |

## 11. Six-hour plan and checklist

See README "Time log" and DECISION_NOTE "Omissions". The submission checklist is at the end of README.md.
