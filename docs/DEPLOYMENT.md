# 🚀 Deployment & setup

Local setup, environment variables, Neon, Vercel, and the Colab real-model run.

← [Back to README](../README.md)

---

## 💻 Local setup

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
```

1. Copy the supplied assignment pack (`data/`, `provenance/`, `reference/`, …) into the repo root. It's git-ignored and never modified.
2. Optionally verify it: `python tools/check_pack.py`.
3. Run:

| Task | Command |
|---|---|
| Create tables | `python -m kvis.cli initdb` |
| Import the pack | `python -m kvis.cli import` |
| Analyse (recorded real-model outputs) | `python -m kvis.cli analyse --mode replay` |
| Write the JSON deliverable | `python -m kvis.cli output --active-hours <h>` → `out/analysis_output.json` |
| Run the app | `uvicorn api.index:app --port 8000` → http://127.0.0.1:8000 |
| Tests | `pytest -q` |
| Evaluation | `python -m eval.run` |
| HTTP walk-through | `python scripts/demo_flow.py [base-url]` |

---

## 🔧 Environment variables

### Required (`.env.example`)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Neon connection string (`…?sslmode=require&channel_binding=require`). Empty → local SQLite file |
| `ANALYST_TOKEN` / `REVIEWER_TOKEN` | Long random strings; each maps to one identity and role |
| `ANALYST_USERNAME` / `ANALYST_PASSWORD` | Password login for the analyst |
| `REVIEWER_USERNAME` / `REVIEWER_PASSWORD` | Password login for the reviewer |
| `DEMO_LOGIN` | `true` → the login page shows the demo accounts with one-click sign-in |
| `LLM_MODE` | `replay` (recorded real-model outputs), `stub`, `local` or `live` |

### Optional (sensible defaults in code)

| Variable | Default | Purpose |
|---|---|---|
| `ANALYST_ACTOR` / `REVIEWER_ACTOR` | `analyst-1` / `reviewer-1` | Display names in the audit log |
| `APP_DB_PATH` | `./kvis.db` (`/tmp/kvis.db` on Vercel) | SQLite file when `DATABASE_URL` is empty |
| `PACK_DIR` | repo root | Where `data/` and `provenance/` live |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434/v1` / `qwen2.5:7b-instruct` | `local` mode |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | — / `claude-opus-5-5` | `live` mode, **only with access approved by the hiring team** |
| `LIVE_BUDGET_USD` | `5` | Hard cost cap for `live` |
| `LLM_TIMEOUT_S` / `LLM_MAX_RETRIES` / `LLM_MAX_OUTPUT_TOKENS` | `60` / `2` / `1500` | Model call bounds |
| `ANALYSIS_TIME_BUDGET_S` | `45` | Seconds of work per analysis batch (fits Vercel's 60 s limit) |
| `MIN_COVERAGE` | `0.8` | Below this, a segment's index is `null` |
| `REVIEW_SLA_S` | `604800` | After this, a submitted version is flagged overdue (never auto-approved) |

---

## 🐘 Neon

1. Create a Neon project and copy the **pooled** connection string.
2. Put it in `DATABASE_URL` and check that it ends with `channel_binding=require`. A truncated `requir` breaks the connection.
3. Run `python -m kvis.cli initdb && python -m kvis.cli import && python -m kvis.cli analyse --mode replay`. Tables are also created automatically when the app starts.
4. Optionally, run the test suite on a throwaway branch: `KVIS_TEST_DATABASE_URL=<branch url> pytest`. ⚠️ This drops tables there.

---

## ▲ Vercel

| Setting | Value |
|---|---|
| Framework preset | Other |
| Routing | [`vercel.json`](../vercel.json): `/api/*` → `api/index.py`; `public/` served as static files |
| Function | Python, `maxDuration` 60 s; `kvis/`, `replay/` and (if present) `data/` bundled |
| Environment | The **required** variables above (Production) |

1. Import the GitHub repo into Vercel (or run `vercel --prod`).
2. Add the environment variables, then deploy. Pushes to `main` redeploy automatically.
3. The real-model analysis is loaded into Neon once, from a local machine, with `--mode replay`. The deployed app only reads it, so Vercel never calls a model.

To revoke access, change the passwords or tokens in Vercel and redeploy, or set `DEMO_LOGIN=false`.

---

## 🤖 Real-model run on Google Colab

Use this when there's no local GPU. Notebook: [`notebooks/record_replay_colab.ipynb`](../notebooks/record_replay_colab.ipynb).

| Step | Action |
|---|---|
| 1 | GitHub → Settings → Developer settings → Fine-grained token: this repo only, **Contents: read-only** |
| 2 | Colab: open the notebook from GitHub; **Runtime → T4 GPU**; add the token as secret `GH_TOKEN` (notebook access on) |
| 3 | Zip the pack's `data/` folder as `data.zip` |
| 4 | Run cells 1–5: GPU check, Ollama + `qwen2.5:7b-instruct` (8k context, temperature 0), clone, upload `data.zip`, tests |
| 5 | Cell 6: `analyse --mode local --record` (about 10–20 min) → `replay/classify_v1.local.jsonl` |
| 6 | Cell 7: `EVAL_MODE=local python -m eval.run` (run it in the background with `nohup … &` if the tab might reload) |
| 7 | Download `replay/classify_v1.local.jsonl`, `eval/report.md`, `eval/results.json` into the repo |
| 8 | Locally: `python -m kvis.cli analyse --mode replay` (writes to Neon), then commit and push |
| 9 | Delete the GitHub token |

Replay keys are a hash of the prompt-template version, the response ID and the exact model input, so a change to the
prompt or the rules is detected as a miss instead of silently reusing a stale answer.
