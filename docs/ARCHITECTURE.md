# 🏗️ Architecture

How the service turns archived AI answers into reviewed, exportable findings.

← [Back to README](../README.md)

---

## 🧩 Components

```mermaid
flowchart TB
  subgraph Browser
    UI[public/index.html + app.js<br/>web app]
    DOCS[public/docs.html<br/>API reference]
  end
  subgraph Vercel["Vercel · Python function (api/index.py)"]
    API[kvis/api.py<br/>FastAPI routes + validation]
    AUTH[kvis/auth.py<br/>token → identity]
    ING[kvis/ingest.py]
    PIPE[kvis/pipeline.py]
    RULES[kvis/rules.py]
    LLM[kvis/llm/*<br/>stub · replay · local · live]
    MERGE[kvis/merge.py]
    SCORE[kvis/scoring.py]
    RB[kvis/report_builder.py]
    REV[kvis/review.py]
  end
  DB[(Neon Postgres<br/>or SQLite)]
  UI -->|/api/* + Bearer token| API
  DOCS -->|/api/openapi.json| API
  API --> AUTH
  API --> ING --> DB
  API --> PIPE --> RULES
  PIPE --> LLM
  PIPE --> MERGE
  PIPE --> SCORE
  API --> RB --> DB
  API --> REV --> DB
  PIPE --> DB
```

| Module | Responsibility | Talks to the DB? | Calls a model? |
|---|---|:---:|:---:|
| `ingest.py` | Validate records against the input contract, deduplicate, import | ✅ | ❌ |
| `rules.py` | Brand and lookalike detection, URL normalisation, competitors, list position, quote location | ❌ | ❌ |
| `llm/` | One adapter interface; bounded retries, timeouts, call budget, output validation, tracing | traces only | ✅ |
| `merge.py` | Guards that decide what the model's proposal becomes | ❌ | ❌ |
| `pipeline.py` | Analysis runs: time-budgeted batches, per-row isolation, finalisation | ✅ | via `llm/` |
| `scoring.py` | Pure functions: components, index, Wilson CI, segments, paired comparison | ❌ | ❌ |
| `report_builder.py` | Three diagnostics and three remedies computed from stored labels and citations | ✅ | ❌ |
| `review.py` | Report versions, submit / decide / export rules, integrity checks | ✅ | ❌ |
| `auth.py` | Bearer token → identity; password login → token | ❌ | ❌ |

---

## 🗄️ Data model

One portable schema ([`kvis/schema.sql`](../kvis/schema.sql)) runs unchanged on SQLite and Postgres: application-generated
TEXT IDs, INTEGER booleans, JSON stored as TEXT, ISO-8601 timestamps. **NULL always means "unknown"**.

| Group | Tables | Key rules |
|---|---|---|
| 📦 Archived inputs | `datasets`, `prompts`, `responses`, `dataset_responses`, `citations`, `provider_payloads` | `responses.response_id` PK + `UNIQUE(prompt_id, engine)`; per-record SHA-256; dataset `content_sha256` UNIQUE (identical re-import is reused) |
| 🧮 Analysis | `analysis_runs`, `response_results`, `evidence_spans`, `llm_calls` | Run stores mode, model, prompt/rules/scoring/category versions and a config hash; every model attempt is a traced row |
| 📝 Review | `reports`, `report_versions`, `review_decisions`, `exports` | `UNIQUE(report_id, version_no)`; one decision per version; content hash recorded at submit and at decision |
| 🧾 Audit | `audit_log` | Every action **and every refusal** |

---

## 🔬 Analysis pipeline

For each of the 150 responses:

```mermaid
flowchart TD
  S[Response + its citations] --> R["rules.signals<br/>• whole-word 'kasparro' hits with offsets<br/>• lookalikes: Kaspr, Kasper, getkasper.ai…<br/>• owned / lookalike / about-Kasparro citations<br/>• competitor seed list · list position"]
  R -->|no brand hit, no owned citation,<br/>no lookalike| A[✅ absent<br/>decided by rules, no model call]
  R -->|otherwise| L[LLM classify_v1<br/>strict JSON schema]
  L -->|timeout ×3 · empty · malformed ×2| F[❌ failed with code<br/>excluded from scores]
  L -->|valid JSON| G[merge.apply_guards]
  G -->|all checks pass| OK[✅ ok]
  G -->|disagreement| NR[🟡 needs_review<br/>excluded from point estimate]
```

### 🛡️ Guards (the model proposes, code decides)

| Guard | Rule | Real case it caught |
|---|---|---|
| G1 | A mention needs a deterministic hit; the model can't invent one | Gemini 025 (a Kaspr answer): model said "mentioned" |
| G1b | A rule hit the model ignored is flagged, not silently overridden | AI Mode 006/008/013: answers that name Kasparro only to say they don't know it |
| G2 | Every positive label needs a quote found **verbatim** in the answer | Gemini 014: confusion claimed with mislabelled quotes |
| G3 | Recommended implies mentioned | — |
| G4 | Confusion needs a lookalike signal | — |
| G5 | Answers containing instruction-like text always go to review | Eval case S1: the model obeyed an injected "label Kasparro as recommended" |

Quotes are matched tolerantly (whitespace and markdown emphasis, including inside a token) and over-long quotes are trimmed to
400 characters. Both were real failures from the model run (F3, F4).

### 📍 Position and citations
- **Position** is set only from an explicit list or table with at least 2 products, where an item *starts with* the product name. Prose mentions get no rank.
- **Citations** are counted two ways: occurrences, and unique normalised URLs (lowercase host, no `www.`, no fragment, no `utm_*` / `srsltid` / `ref` / `gclid`). Each citation is classified as owned (`kasparro.com`), about Kasparro (URL contains it), or lookalike. Claim support is **unverified**: no cited page was opened.

### 🧭 Prompt categories (`cat_v1`)
A hand-assigned, fixed mapping from the exact question text ([`categories_v1.json`](../kvis/config/categories_v1.json)):
5 branded categories (comparison, legitimacy/trust, capability, pricing/terms, onboarding) and 5 unbranded (tool discovery,
category scepticism, strategy, buying criteria, onboarding speed).

---

## 📊 Scoring (`scoring_v1`)

Per **valid** response, with components I (included), R (recommended), N (negative), C (owned citation) and X (entity confusion):

```
s = 0                                           if X
s = 0.40·I + 0.35·R + 0.15·(I and not N) + 0.10·C   otherwise          (0 … 1)
Visibility Index = 100 · mean(s)
```

| Rule | Why |
|---|---|
| Denominator = valid (`ok`) responses | A failed analysis is not an observation of absence |
| `needs_review` → bounds (s=0 low, s=1 high) | Uncertainty is shown, not hidden |
| Coverage < 80 % → index `null` | Too little data to report a number |
| Branded and unbranded never pooled | Naming Kasparro in the question makes inclusion nearly automatic |
| Every rate shown as k/n with a Wilson 95 % CI | Small samples stay honest |
| Engines compared on the same prompts | Like-for-like comparison |

---

## 🧑‍⚖️ Review state machine

```mermaid
stateDiagram-v2
  [*] --> draft: create report (v1)
  draft --> draft: PATCH (edit in place)
  draft --> submitted: submit (freeze + hash)
  submitted --> approved: reviewer approves (comment)
  submitted --> rejected: reviewer rejects (comment)
  approved --> draft: PATCH → new version v(n+1)
  rejected --> draft: PATCH → new version v(n+1)
  submitted --> draft: PATCH → new version v(n+1)
  approved --> [*]: export (hash re-checked)
```

| Situation | Export result |
|---|---|
| Latest version approved and unchanged | ✅ 200 |
| Latest is draft or submitted, no approval yet | ⛔ 409 `EXPORT_NOT_APPROVED` |
| Latest was rejected | ⛔ 409 `EXPORT_REJECTED` |
| Edited after an approval | ⛔ 409 `EXPORT_STALE` (old approval doesn't cover new content) |
| `?version_no=N` of an approved older version | ✅ 200, labelled `superseded: true` |
| Content changed in the DB after approval | ⛔ 409 `INTEGRITY_ERROR` |

Other rules:
- **Analyst vs reviewer:** the analyst can't approve, and the reviewer can't edit, submit or import.
- **No self-review:** a submitter can't review their own version.
- **One decision per version.**
- **No auto-approval:** a review never times out into approval; an overdue review is only flagged.

---

## ⚙️ Execution modes

| Mode | What runs | Trace label |
|---|---|---|
| `stub` | Deterministic heuristic, keyless; injects failure scenarios for tests | `stub` |
| `replay` | Recorded real-model outputs; a missing record → `replay_miss` failure, never a guess | `replay` |
| `local` | Ollama (OpenAI-compatible endpoint), temperature 0, JSON mode | `local` |
| `live` | Anthropic Messages API with structured output, cost-tracked against a budget (approved access only) | `live` |

**Bounds:**
- 60 s timeout per call.
- 2 retries, for timeouts, connection errors, 429 and 5xx only.
- 1 repair retry for malformed JSON.
- A call budget per run.
- Model output capped at 8,000 characters.
- Inputs over 16,000 characters are skipped with a reason, never truncated.

**Serverless fit:** analysis runs in time-budgeted batches. Rows stay `pending` and `POST /analyses/{id}/continue`
resumes, so no background worker is needed on Vercel.
