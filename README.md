<div align="center">

# 🔎 Kasparro Visibility Review

**How does Kasparro show up in AI answers, what evidence supports that, and what should change next?**

An analysis service with a human-review workflow. It turns **50 prompts × 3 AI engines = 150 archived answers**
(ChatGPT, Gemini and Google AI Mode) into evidence-backed labels, transparent scores, three diagnostics and three
prioritised remedies. A reviewer must approve a version before it can be exported.

![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)
![Postgres](https://img.shields.io/badge/Neon-Postgres-00E599?logo=postgresql&logoColor=white)
![Vercel](https://img.shields.io/badge/Deployed%20on-Vercel-000000?logo=vercel&logoColor=white)
![Model](https://img.shields.io/badge/LLM-Qwen2.5--7B%20via%20Ollama-6E56CF)
![Tests](https://img.shields.io/badge/tests-49%20passing-2EA44F)

**[🌐 Live app](https://kasparro-assignment-theta.vercel.app)** · **[📘 API reference](https://kasparro-assignment-theta.vercel.app/docs.html)** · **[📝 Decision note](DECISION_NOTE.md)** · **[📊 Evaluation report](eval/report.md)**

</div>

---

## 🔗 Links

| | |
|---|---|
| 🌐 **Live application** | https://kasparro-assignment-theta.vercel.app |
| 📘 **API reference** | https://kasparro-assignment-theta.vercel.app/docs.html (Swagger UI at `/api/docs`) |
| 💻 **Source code** | https://github.com/SamP231004/Kasparro_Assignment (private) |
| 👤 **Author** | Samarth Patel: [Portfolio](https://samp231004.github.io/Portfolio/) · [GitHub](https://github.com/SamP231004) · [LinkedIn](https://www.linkedin.com/in/samp231004/) |

### 🔐 Demo accounts

The sign-in page offers both accounts as one-click buttons, so reviewers don't need to type anything.

| Role | Username | Password | Can do |
|---|---|---|---|
| 🧑‍💻 Analyst | `analyst` | `Kasparro-Analyst-2026` | Import data, run analyses, create and edit reports, submit, export |
| 🧑‍⚖️ Reviewer | `reviewer` | `Kasparro-Reviewer-2026` | Approve or reject a submitted version (comment required), export |

> Roles are enforced by the server from the token issued at sign-in. The UI only hides actions a role can't take.

---

## 🎯 Results at a glance

Real-model run: Qwen2.5-7B-Instruct, recorded and replayed. All **150/150** responses are accounted for: 144 labelled, 6 sent to human review, 0 failed.

| | Prompts that **name** Kasparro | **Discovery** prompts (don't name it) |
|---|---|---|
| Kasparro included | **67 / 69** | **0 / 75** |
| Recommended | 7 / 69 | 0 / 75 |
| Negative characterisation | 14 / 69 | 0 / 75 |
| Mixed up with another product (e.g. *Kaspr*) | 7 / 69 | 0 / 75 |
| Visibility index (0–100) | **52.0** (bounds 47.8–55.8) | **0.0** |

By prompt category, the weakest branded area is **legitimacy & trust** questions (8 of 17 negative, index 47.7); every discovery category is 0 (full table on the app's overview and in [out/analysis_output.json](out/analysis_output.json)).

**The three diagnostics** (each linked to response IDs and verbatim excerpts in the app):

| | Finding | Affected |
|---|---|---|
| **D1** | Kasparro never appears in discovery answers; Semrush (20), Peec AI (18), Profound (17), Otterly (15) and Ahrefs (13) do | 75 answers |
| **D2** | The sources engines cite about Kasparro are job listings and its homepage, not independent reviews | 38 answers |
| **D3** | Answers that name Kasparro often prefer a competitor or doubt its evidence | 14 answers |

**Remedies:** the top priority is an *investigation* of the sources behind discovery answers, then entity disambiguation and evidence-backed positioning. See [DECISION_NOTE.md](DECISION_NOTE.md).

---

## 🧭 Try it in 2 minutes

1. Open the **[live app](https://kasparro-assignment-theta.vercel.app)** and click **Analyst demo**.
2. **Overview** shows the headline numbers and the engine comparison. **Responses** lets you click any row to see the archived answer with the model's quotes highlighted.
3. **Reports & review** → **New report** → **Submit v1 for review**.
4. Sidebar → **Switch to reviewer view** → add a comment → **Approve** (or **Reject** to see export blocked).
5. Switch back → **Export latest**. Edit again and export is refused as *stale* until the new version is reviewed.

---

## 🏗️ How it works

```mermaid
flowchart LR
  A[📦 Archived pack<br/>50 prompts · 150 answers<br/>2,439 citations] -->|validate + dedupe| B[(🗄️ Neon Postgres)]
  B --> C[🧮 Deterministic rules<br/>brand & lookalike match<br/>citations · list position]
  C -->|only if Kasparro or a<br/>lookalike appears| D[🤖 LLM step<br/>Qwen2.5-7B]
  D --> E[🛡️ Guards<br/>verbatim quotes · no invented<br/>mentions · injection check]
  C --> E
  E --> F[📊 Scoring<br/>k/n · CI · coverage]
  F --> G[📝 Report v1<br/>3 diagnostics · 3 remedies]
  G --> H{🧑‍⚖️ Review}
  H -->|approved| I[📤 Export]
  H -->|rejected / edited| G
```

| Principle | How it shows up |
|---|---|
| 🧾 **Evidence first** | Every model label needs a quote that code finds verbatim in the archived answer |
| 🧮 **Deterministic where possible** | Counts, mentions, citations, positions, scores and permissions are all plain code |
| 🚫 **Failures stay visible** | A failed analysis is never scored as zero or "absent"; it's excluded from the denominator and listed |
| 🔒 **Review controls export** | Hash-frozen versions; only the approved, unchanged version can be exported |
| ❓ **Unknown stays unknown** | Null model versions, null `force_web_search` and missing dates are never filled in |

Full details: **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## 🧰 Tech stack

| Layer | Choice |
|---|---|
| Backend | Python, FastAPI, Pydantic v2 |
| Database | Neon Postgres (production) · SQLite (local and tests) via one portable SQL layer |
| Model | Qwen2.5-7B-Instruct via Ollama on a free Google Colab T4 GPU, recorded for replay; adapters for stub, replay, local and live (Anthropic) |
| Frontend | Plain HTML, CSS and JavaScript (no build step), light and dark themes |
| Hosting | Vercel (Python serverless function and static files) |
| Quality | pytest (49 tests), deterministic evaluation harness, Playwright screenshots for UI checks |

Why each was chosen: **[docs/TECH_STACK.md](docs/TECH_STACK.md)**.

---

## 🚀 Quick start (local)

```bash
# 1. setup (Python 3.12+)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                     # set tokens and passwords; leave DATABASE_URL empty for SQLite

# 2. put the supplied assignment pack (data/, provenance/, …) in the repo root; it is git-ignored

# 3. load data and analyse (replay = recorded real-model outputs, no model needed)
python -m kvis.cli initdb
python -m kvis.cli import
python -m kvis.cli analyse --mode replay      # no model download; local mode would pull qwen2.5:7b-instruct (~4.7 GB)

# 4. run
uvicorn api.index:app --port 8000          # UI http://127.0.0.1:8000 · API reference /docs.html

# 5. verify
pytest -q                                  # 49 tests
python -m eval.run                         # writes eval/report.md
python scripts/demo_flow.py                # full HTTP walk-through incl. refusals
```

Environment variables, Neon, Vercel and the Colab run: **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

---

## 📚 Documentation

| Document | What's inside |
|---|---|
| 📝 [DECISION_NOTE.md](DECISION_NOTE.md) | One-page decisions: scoring, backend, review, top remedy, failures, risks, omissions |
| 🏗️ [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, analysis pipeline, guards, scoring, review state machine |
| 🧰 [docs/TECH_STACK.md](docs/TECH_STACK.md) | Every technology used, why, and what was considered instead |
| 🛠️ [docs/BUILD_JOURNEY.md](docs/BUILD_JOURNEY.md) | How it was built, step by step: exploration, plan, Neon, the Colab model run, the failures found, the UI |
| 🧪 [docs/EVALUATION.md](docs/EVALUATION.md) | Gold set, baseline vs pipeline, failures F1–F5, limits |
| 📡 [docs/API.md](docs/API.md) | Endpoints, roles, error codes, example requests |
| 🚀 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local setup, environment variables, Neon, Vercel, Colab notebook |
| 🗺️ [docs/PLAN.md](docs/PLAN.md) | The original implementation plan and what changed |
| 📊 [eval/report.md](eval/report.md) | Generated evaluation report from the real-model run |

---

## ✅ Assignment requirements

| Requirement | Status | Where |
|---|---|---|
| Every response gets a result, failure or skip reason | ✅ | `response_results.status` · [ARCHITECTURE](docs/ARCHITECTURE.md#-analysis-pipeline) |
| Absent / mentioned / recommended / negative, competitors, position, citations | ✅ | `kvis/rules.py`, `kvis/merge.py` |
| Transparent score; failures not scored as 0 | ✅ | `kvis/scoring.py`, `tests/test_scoring.py` |
| At least one substantive LLM step | ✅ | Semantic labelling with Qwen2.5-7B · `kvis/llm/` |
| Persist inputs, results, versions, decisions | ✅ | `kvis/schema.sql` |
| `/datasets`, `/analyses`, `PATCH /reports`, `/submit`, `/decision`, `/export`, health, API docs | ✅ | [docs/API.md](docs/API.md) · `/docs.html` |
| Bounded timeouts, retries, calls and output; malformed or empty handling | ✅ | `kvis/llm/classifier.py`, `tests/test_llm_failures.py` |
| Controlled fixture for failure scenarios | ✅ | [`tests/fixtures/failure_injection.json`](tests/fixtures/failure_injection.json) |
| Live / local / replay / stub labelled on every trace; `.env.example` | ✅ | `llm_calls.mode` |
| Untrusted text can't change authority | ✅ | Token-only identity, schema-only model output, injection guard (F5) |
| Duplicate import handling | ✅ | `kvis/ingest.py`, `tests/test_ingest.py` |
| Analyst / reviewer from config; wrong role, rejection, edit-after-approval | ✅ | `kvis/review.py`, `tests/test_review_flow.py` |
| ≥ 8 hand-labelled + 2 edge cases, P/R, baseline, failure → fix → regression | ✅ | [docs/EVALUATION.md](docs/EVALUATION.md) |
| Compare engines and prompt categories with denominators | ✅ | Overview page · `by_segment_engine` and `by_category` in [out/analysis_output.json](out/analysis_output.json) |
| Scores, coverage, 3 diagnostics, 3 remedies, active time (JSON) | ✅ | [out/analysis_output.json](out/analysis_output.json) |
| Model config, calls, tokens, time and cost recorded | ✅ | [docs/BUILD_JOURNEY.md](docs/BUILD_JOURNEY.md#-run-measurements) · `llm_calls` table |
| README, decision note, real-model adapter and keyless replay | ✅ | This file · [DECISION_NOTE.md](DECISION_NOTE.md) |

---

## 🗂️ Repository layout

```
api/index.py              Vercel / ASGI entry: API at /api, static UI locally
kvis/                     the service
  api.py                  routes, request models, errors
  ingest.py               validation and idempotent import
  rules.py · merge.py     deterministic signals and model guards
  llm/                    stub · replay · ollama · anthropic adapters, bounded classifier
  pipeline.py             analysis runs (time-budgeted, resumable)
  scoring.py              pure scoring functions
  report_builder.py       diagnostics and remedies from stored labels
  review.py               versions, decisions, export gate
  schema.sql              portable SQLite / Postgres schema
public/                   web app (index.html, app.js, style.css) and API reference (docs.html)
eval/                     gold set, baseline, grader, runner, report
tests/                    49 engineering tests
notebooks/                Colab notebook used for the real-model run
replay/                   75 recorded model outputs
docs/                     project documentation
```

---

## 👤 Author

**Samarth Patel** · [Portfolio](https://samp231004.github.io/Portfolio/) · [GitHub](https://github.com/SamP231004) · [LinkedIn](https://www.linkedin.com/in/samp231004/)

Built with Claude Code as an AI coding assistant; every result was run and checked. Details in [docs/BUILD_JOURNEY.md](docs/BUILD_JOURNEY.md#-ai-assistance).

<sub>This is a simulated client-report exercise. It doesn't contact customers, publish findings, change any website or execute remedies.</sub>
