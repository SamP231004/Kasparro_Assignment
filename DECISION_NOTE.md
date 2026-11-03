# 📝 Decision note

**Kasparro Visibility Review** · Samarth Patel · [🌐 Live app](https://kasparro-assignment-theta.vercel.app) · [📘 API](https://kasparro-assignment-theta.vercel.app/docs.html) · [📖 README](README.md)

---

### 📊 Scoring and aggregation
- **Unit:** one archived response. **Denominator:** *valid* (`ok`) responses only. Failed or skipped rows are listed, never scored 0; `needs_review` rows set the bounds (s = 0 / s = 1) instead of the point estimate.
- **Formula:** `s = 0.40·included + 0.35·recommended + 0.15·(included and not negative) + 0.10·owned citation`, and `s = 0` when the answer describes a different product. Index = 100 · mean(s).
  - *Why these weights:* inclusion is the precondition, recommendation carries the business value, criticism removes the "clean mention" credit, and an owned citation is weak evidence.
- **Reported as:** every component as k/n with a Wilson 95 % CI; coverage below 80 % makes the index `null`.
- **Never pooled:** branded and discovery prompts are reported separately (67/69 vs 0/75 included), and engines are compared on the same prompts.
- *Rejected:* one blended score (hides the split), rank-weighted scoring (Kasparro has a list position in only 6 of 150 answers).

### 🏗️ Backend, review and reliability
- **Stack:** FastAPI with portable SQL (SQLite locally, Neon in production) on Vercel. Analysis runs in time-budgeted batches with `/continue`, so no queue is needed.
- **Model proposes, code decides:** every label needs a quote found verbatim in the answer. The model can't invent mentions, position is set by code, and instruction-like text forces review. Each row commits on its own.
- **Review:** identity comes only from server-side tokens (or password login that issues them). Submit freezes a SHA-256 that export re-checks. Any edit after review forks a new draft, and an old approval exports only its own version.
- *Rejected:* a pure-LLM classifier (unverifiable), background workers (not on Vercel), stale stored as a state (computed instead).

### 🤖 Real-model run
- **Model:** Qwen2.5-7B-Instruct via Ollama on a **free Colab T4** (no local GPU, no paid credits), temperature 0, 8k context. 76 calls · 147k input / 11k output tokens · about 10 min · $0. Recorded to `replay/` and replayed into Neon with the current guards.
- **Coverage:** 150/150 accounted for: **144 ok · 6 needs review · 0 failed**.
- **Test split vs regex baseline:** negative F1 **1.0** vs 0.67; entity confusion **0.67** vs 0.0; mention 1.0 for both.

### 🎯 Top remedy (R1): investigate the source gap behind discovery answers
- **Evidence:** 0/75 discovery answers include Kasparro, while Semrush (20), Peec AI (18), Profound (17), Otterly (15) and Ahrefs (13) recur. Citations about Kasparro are its homepage plus job listings, LinkedIn, a v0.app page and a scam-checker; no reviews (from URLs; pages not opened).
- **Action:** first rank the domains that discovery answers cite and check Kasparro's presence on them; only then plan legitimate third-party evidence.
- **Validation:** re-run the 25 discovery prompts × 3 engines with the same settings at least twice; compare k/75 with its CI. No ranking promise.

### 🐞 Failure → fix (each with a regression test)
| | Failure | Fix |
|---|---|---|
| F1 | Kaspr answers scored as clean absences | Lookalike detection + `entity_confusion` |
| F2 | 27 feature bullets parsed as rankings | An item must start with a product name (6 left) |
| F3 | Over-long model quote failed the answer | Trim the quote to the limit |
| F4 | Exact quote rejected over `**` inside a token | Emphasis-tolerant matcher |
| F5 | Model obeyed an injected instruction | Instruction-like text forces review |

### ⚠️ Largest risk
- **Small evidence base:** one capture per prompt and engine; one model run, which wasn't fully repeatable (G05); a 9-case test split with draft gold labels; a 7B model.
- **So:** diagnosis D3 and the semantic labels are indicative. Mentions, inclusion, citations and positions are deterministic.

### ✂️ Unfinished work and deliberate omissions
- **Unfinished:** none of the required items. Everything below is a deliberate scope cut, not a broken feature.
- Opening cited pages; repeated runs.
- Approval expiry (proposed: expire when the rules or scoring version changes) and concurrent-edit locking (proposed: `If-Match` on the content hash).
- Crash recovery of `pending` rows; pytest against Neon (the Neon path *was* exercised by the CLI and the HTTP demo).

### ❓ Questions before release
1. Is B2B SaaS in Kasparro's scope? This decides whether "primarily retail/CPG" is accurate or a misrepresentation.
2. Which third-party profiles does Kasparro control (for `sameAs`)?
3. Should demo login stay enabled after the review?

### 🤝 AI assistance
I used Claude Code for code, tests, evaluation, UI and docs, and for drafting the gold labels. Everything was run and checked: **49 tests pass**, the evaluation runs in one command, the HTTP demo passes against Neon, and the UI was reviewed through screenshots. The semantic labels come from Qwen, not the assistant. I reviewed and signed off the gold labels.

**⏱️ Active time:** 3 h 15 min (10:00 AM – 1:15 PM)
