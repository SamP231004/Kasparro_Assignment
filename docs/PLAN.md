# 🗺️ Implementation plan

The plan written before coding, and what changed while building it.

← [Back to README](../README.md)

---

## 🎯 Goal

Build a small, runnable backend that answers three questions about this snapshot:
- Where does Kasparro appear to be winning or losing?
- What evidence supports that?
- What should be investigated or changed next?

It must cover 150 archived answers, with transparent scores, three diagnostics, three remedies and a human review that
controls export. The assignment caps the work at six active hours.

## 🧱 Planned architecture

| Decision | Plan |
|---|---|
| Stack | Python + FastAPI; portable SQL on SQLite (local) and Neon Postgres (production); Vercel |
| Model step | One LLM call per response that needs semantic judgement; everything countable stays deterministic |
| Modes | `stub` (keyless), `replay` (recorded), `local` (Ollama), `live` (hosted, approved only); every trace labelled |
| Serverless fit | Time-budgeted analysis batches with `/continue`; no background workers |
| Identity | Two tokens from server config; caller-supplied roles rejected |

## 🔬 Planned pipeline

1. **Rules:** whole-word brand match with offsets; lookalike names (Kaspr, Kasper, …); owned and lookalike citations; competitor seed list; list position.
2. **Skip the model** when nothing points at Kasparro: absent, decided by rules.
3. **LLM step:** strict JSON (labels, negative types, competitors, verbatim evidence, confidence).
4. **Guards:** no invented mentions; every label backed by a verified quote; recommended implies mentioned; position set by code.
5. **Store everything:** rule signals, raw model output, evidence spans with offsets, one trace row per call.

## 📊 Planned scoring

`s = 0 if confused else 0.40·I + 0.35·R + 0.15·(I ∧ ¬N) + 0.10·C`, averaged over **valid** responses.

| Rule | Detail |
|---|---|
| Denominators | Failed rows excluded; `needs_review` sets the bounds |
| Minimum coverage | Below 80 %, the index is `null` |
| Rates | Wilson CIs on every rate |
| Segments | Branded and unbranded never pooled |
| Comparisons | Engines compared on the same prompts |

## 🧑‍⚖️ Planned review

`draft → submitted → approved | rejected`.
- **Frozen versions:** submit stores a content hash.
- **Edits fork:** editing a reviewed version creates a new draft.
- **Export checks:** the hash is re-checked at export; an old approval exports only its own version, labelled superseded.

## 🧪 Planned evaluation

- **Gold set:** at least 8 real cases plus 2 synthetic, labelled before tuning, with a dev/test split.
- **Comparison:** regex baseline against the pipeline; per-label precision, recall and F1.
- **Report checks:** diagnostic-claim and remedy checks with a planted unsupported claim; independent score recomputation.
- **Failures:** at least one failure → diagnosis → fix → regression.

## ⏱️ Planned time budget (6 h)

| Block | Work |
|---|---|
| 0:00–0:40 | Scaffold, schema, ingest + validation + idempotency |
| 0:40–1:10 | Hand-label the gold set (before tuning), categories |
| 1:10–1:50 | Rules, citations, baseline |
| 1:50–2:50 | LLM adapters, prompt, guards, pipeline |
| 2:50–3:20 | Scoring, report builder |
| 3:20–4:15 | Auth, review state machine, export, tests |
| 4:15–5:10 | Evaluation runner, real-model run, failure → fix |
| 5:10–6:00 | Outputs, README, decision note |

---

## 🔄 What changed during the build

| Planned | What actually happened | Why |
|---|---|---|
| Real model via local Ollama | Ran Ollama on a **free Google Colab T4**, recorded the outputs, and replay everywhere else | No local GPU; no approved hosted key |
| One documented failure | **Five** (F1–F5), three of them found only by the real model | See [EVALUATION.md](EVALUATION.md) |
| Model labels verified by quotes | Added an **injection guard** (G5), quote trimming and an emphasis-tolerant matcher | Real-model failures F3–F5 |
| Per-row database queries | **Batched** inserts and citation loading | Neon round trips made the import take minutes |
| Paste-a-token UI | Password login with **demo accounts**, one-click sign-in, role switch | Reviewers (HR) need a frictionless demo |
| Minimal UI | Full redesign: dashboard, evidence drawer, version timeline, structured editor, API reference | Submission and live demo quality |
| `PLAN.md` at the root | Documentation split into `docs/` | Easier to review |
