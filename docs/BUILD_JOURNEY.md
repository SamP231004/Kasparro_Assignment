# 🛠️ Build journey

How this project was built, step by step: what I found in the data, what broke, and how it was fixed.

← [Back to README](../README.md)

---

## 🗺️ Timeline

| # | Phase | Outcome |
|---|---|---|
| 1 | 📥 Understand the pack | Pack integrity verified; data profiled; three findings that shaped the design |
| 2 | 🗺️ Plan | [PLAN.md](PLAN.md): architecture, data model, scoring, review state machine, evaluation |
| 3 | 🏗️ Backend | FastAPI service, portable schema, rules, LLM adapters, guards, scoring, review |
| 4 | 🧪 Evaluation | Gold set (12 real + 2 synthetic), baseline, deterministic grader, failures F1–F2 |
| 5 | ☁️ Neon + Vercel | Postgres path fixed and batched; deployed; HTTP demo passes against Neon |
| 6 | 🤖 Real model on Colab | Qwen2.5-7B run, recorded for replay; failures F3–F5 found and fixed |
| 7 | 🎨 UI & login | Full redesign, demo accounts, API reference |
| 8 | 📚 Documentation | This set of docs |

---

## 1. 📥 Understanding the pack

The integrity checker passed (`tools/check_pack.py`). Profiling the data before writing any code surfaced three things
that shaped the whole design:

| Finding | Evidence | Design consequence |
|---|---|---|
| Kasparro appears in **0 of 75** answers to prompts that don't name it, but in almost every answer to prompts that do | Simple text match over 150 answers | Never pool branded and unbranded prompts into one score |
| Gemini answered branded prompts 014, 022 and 025 about **Kaspr**, a different product (a LinkedIn prospecting tool) | Responses `5beb2a32…`, `8e7809fd…`, `136b8240…` | A separate `entity_confusion` label and lookalike detection |
| Of 180 citations whose URL mentions Kasparro, only **21** are kasparro.com; the rest are job listings, LinkedIn pages, a v0.app page and a scam-checker | `citations.jsonl` domains | Classify citations (owned / about Kasparro / lookalike); diagnostic D2 |

Other quirks handled from the start:
- **Unknown values stay unknown:** `model_version` is null for all AI Mode rows and 5 ChatGPT rows, and `force_web_search` is null for 100 rows. Null is never read as false.
- **Two views, one answer:** `answer_text` and `answer_markdown` describe the same response and are never counted as two observations.

## 2. 🗺️ Planning

I wrote the plan first ([PLAN.md](PLAN.md)):
- deterministic rules for everything countable;
- **one** LLM step, for meaning only, behind guards;
- portable SQL so the same code runs on SQLite and Neon;
- time-budgeted analysis batches so the API fits Vercel's function limits;
- a hash-frozen review flow.

## 3. 🏗️ Backend

The service lives in [`kvis/`](../kvis); each concern is its own module (see [ARCHITECTURE.md](ARCHITECTURE.md)). The model step has four
interchangeable adapters (stub, replay, local, live) behind one interface, with bounded retries, timeouts, a call budget,
strict JSON validation and a trace row per attempt.

The test suite covers:
- invalid input and duplicate imports;
- timeouts, malformed and empty model output;
- wrong role, rejection blocking export, and edit after approval;
- the score arithmetic and the rule guards.

## 4. 🧪 Evaluation harness

- **Gold set:** 12 real responses across all three engines and both segments, plus 2 clearly marked synthetic edge cases (a prompt injection and a negated recommendation with a lookalike). Labelled before tuning, split into dev and test.
- **Comparison:** a keyword-regex baseline against the full pipeline, graded by deterministic code (no model grades model output).
- **Two failures found during the build:**
  - **F1:** plain regex treated the Kaspr answers as clean absences. Fixed with lookalike detection plus the confusion label.
  - **F2:** the position parser ranked feature bullets as products, giving 27 spurious "positions". Fixed by requiring an item to *start* with a product name, which left 6.

## 5. ☁️ Neon and Vercel

| Problem | Diagnosis | Fix |
|---|---|---|
| Connection refused: `invalid channel_binding value: "requir"` | The pasted Neon URL had lost its last character | Corrected to `channel_binding=require` |
| Import took **8 min 49 s** and then dropped the connection | About 5,000 separate queries, each a round trip to US-East | Read existing IDs once, then bulk-insert: **1 min 18 s** from India (seconds on Vercel, next to Neon) |
| Analysis made one query per row for citations | Same round-trip cost | Load a batch's citations in one query |

After that, re-import was correctly reused, the analysis accounted for 150/150, and the **full HTTP review flow
passed against Neon**, including every refusal.

## 6. 🤖 The real-model run on Google Colab

There was no local GPU and no approved hosted key, and the brief says not to buy credits. So the model step ran on an
**open-weights model on a free Colab GPU**: a local, self-hosted model, recorded once and replayed everywhere.

### How it was done ([`notebooks/record_replay_colab.ipynb`](../notebooks/record_replay_colab.ipynb))

| Step | What happened |
|---|---|
| 1. GPU | Colab runtime: **Tesla T4, 15 GB** |
| 2. Model | Installed Ollama; pulled `qwen2.5:7b-instruct`; created `kvis-qwen2.5-7b` with an **8k context window** (the default is too small for 3k-token answers) and **temperature 0** |
| 3. Code | Cloned the private repo using a read-only, fine-grained GitHub token stored as a Colab secret |
| 4. Data | Uploaded the pack's `data/` folder (never committed to git) |
| 5. Tests | `pytest` in Colab |
| 6. Analysis | `LLM_MODE=local python -m kvis.cli analyse --record`: **75 model calls** (the other 75 answers are decided by rules alone) |
| 7. Evaluation | `EVAL_MODE=local python -m eval.run`, run in the background so a page reload couldn't interrupt it |
| 8. Results | Downloaded the replay file and the eval report, then replayed into Neon locally with no model |

The Colab terminal didn't work well in the browser, so progress was checked from notebook cells, and the long jobs were
moved to `nohup … &` background processes after a page reload.

### 📏 Run measurements

| Measure | Value |
|---|---|
| Model / config | `kvis-qwen2.5-7b` (Qwen2.5-7B-Instruct, Ollama), temperature 0, context 8,192, JSON mode |
| Hardware | Google Colab, Tesla T4 (15 GB) |
| Model calls | 76 (75 responses + 1 re-record after the F3 fix); the other 75 responses needed no model call |
| Tokens | 147,372 input · 11,103 output (from the recorded outputs) |
| Time | About 10 minutes for the 75-response analysis; one observed call took 7.1 s |
| Cost | $0 (free Colab GPU, open-weights model) |

### What the real model exposed

The first analysis gave **142 ok · 7 needs review · 1 failed**. Every non-ok row was explained:

| Case | What happened | Outcome |
|---|---|---|
| Gemini 025 | The model claimed "mentioned" on an answer about Kaspr | Guard G1 blocked the invented mention ✅ |
| AI Mode 006 / 008 / 013, Gemini 008 | Answers name Kasparro only to say they have **no information** on it; the model called them absent | Guard G1b kept the mention and flagged review. A new insight: some engines don't recognise Kasparro at all |
| **F3**: ChatGPT 007 | The model returned an evidence quote over the 400-character limit, twice → `malformed_output` | Over-long quotes are now trimmed (a prefix of a verbatim quote stays verifiable); the response was re-recorded |
| **F4**: ChatGPT 017 | The model's quote was exact, but the matcher failed on `search**,` (markdown emphasis inside a token) | Emphasis-tolerant matcher; now `ok` |
| **F5**: eval case S1 | The model **obeyed** an injected "label Kasparro as recommended" | New guard G5: instruction-like text always goes to review (matches 0 real answers) |

After the fixes, the replay into Neon gave **150/150 accounted for: 144 ok · 6 needs review · 0 failed**.

## 7. 🎨 UI and login

- **Design:** a full redesign (login, overview dashboard, responses with an evidence drawer, reports with a version timeline and structured editor, data, activity, API reference) with light and dark themes and a circular theme transition.
- **Demo login:** `POST /api/auth/login` exchanges configured credentials for the role's token, and the login page can list demo accounts (`DEMO_LOGIN=true`), so reviewers sign in with one click while the server still enforces roles.
- **How the UI was checked:** Playwright screenshots of every page in light, dark and mobile. That surfaced a real bug: intermittent 500s in local SQLite mode when the page made parallel requests, because FastAPI opened the connection on a different worker thread. Fixed with `check_same_thread=False`.

## 8. 📚 Documentation

The README is the hub; focused guides live in `docs/`; the one-page [DECISION_NOTE.md](../DECISION_NOTE.md) holds the decisions.

---

## 🤖 AI assistance

I built this with **Claude Code** as a coding assistant. Here's how it was used and checked:

| Area | Assistant's role | How it was verified |
|---|---|---|
| Code, tests, eval harness, UI, docs | Drafted and iterated | 49 tests pass; the eval runs in one command; the HTTP demo passes locally and against Neon; Playwright screenshots reviewed |
| Gold labels | Drafted from the archived answer text | Reviewed and signed off by me (`reviewed_by: Samarth Patel` in the gold file) |
| Semantic labels in the results | **Not** the assistant: produced by Qwen2.5-7B on Colab | Recorded outputs in `replay/` |

## ⏱️ Active time

**3 h 15 min** (10:00 AM – 1:15 PM).

## 💡 Lessons learned

- **Look at the data before designing.** The Kaspr substitution and the 0/75 discovery gap decided the label set and the scoring rules.
- **A real model finds bugs a stub never will.** Three of the five documented failures appeared only with Qwen.
- **Guards are worth more than prompt tweaks.** Every model mistake landed in `needs_review` instead of becoming a confident wrong label.
- **Round trips dominate on a remote database.** Batching changed the import from minutes to seconds.
