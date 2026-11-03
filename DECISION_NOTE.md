# Decision note

**Scoring and aggregation.**
* **Unit and denominator.** The unit is one archived response. The denominator is *valid* (`ok`) responses.
  Failed, skipped and pending rows are counted and listed, never scored 0. `needs_review` rows are left out of
  the point estimate and set its bounds (s=0 / s=1).
* **Formula.** Per response: `0.40·included + 0.35·recommended + 0.15·(included and not negative) + 0.10·owned citation`.
  A response that describes a different product (entity confusion) scores 0.
* **Why these weights.** Inclusion is the precondition, recommendation carries the business value, criticism
  removes the "clean mention" credit, and an owned citation is weak evidence.
* **What is reported.** Each component is a k/n rate with a Wilson CI, so the index is never the only number.
* **No pooling.** Branded and unbranded prompts are **never pooled**: naming Kasparro in the question makes
  inclusion nearly automatic (72/75 branded answers name it; 0/75 unbranded do). Engines are compared on the
  same prompts.
* **Rejected alternatives.**
  * A single blended score: it hides the branded/discovery split.
  * Rank-weighted scoring: Kasparro has an explicit list position in only 6 of 150 answers.

**Backend, review and reliability.**
* **Architecture.** FastAPI plus portable SQL (SQLite locally, Neon in production), deployed as one Vercel
  function and a static UI. I chose `sqlite3`/`psycopg` with no ORM to keep the schema readable.
* **Serverless analysis.** Analysis is a bounded synchronous flow with a time budget: rows stay `pending` and
  `/continue` resumes. That fits serverless limits without a queue.
* **Model guards.** The model only *proposes* labels. Code checks every quote verbatim, refuses mentions
  without a rule hit, and sets list position itself.
* **Isolation.** Each row commits separately, so one bad record cannot erase valid results.
* **Review.** Identity comes only from configured tokens. Submit freezes a SHA-256 of the content, and export
  re-checks that hash against the approval. Any edit after review forks a new draft, and an old approval
  exports only its own named version, labelled superseded.
* **Alternatives considered.**
  * Background workers: not available on Vercel.
  * A pure-LLM classifier: unverifiable, and it can invent mentions.
  * Storing "stale" as a state: it drifts. Stale is computed instead.

**Top remedy (R1): investigate the source gap behind discovery answers.**
* **Evidence.** Kasparro appears in 0/75 unbranded answers, while Semrush, Peec AI, Profound, Otterly and
  Ahrefs recur. The 180 citation occurrences whose URL is about Kasparro are its homepage (21) plus job
  listings and LinkedIn pages, a v0.app build page and a scam-checker. None are reviews or comparisons
  (from URLs only; pages not opened).
* **Action.** First rank the domains unbranded answers cite and check Kasparro's presence on them. Only then
  plan legitimate third-party evidence.
* **Validation.** Re-run the same 25 unbranded prompts × 3 engines with the same settings at least twice.
  Compare inclusion k/75 (with CI) against this baseline. No ranking promise.

**Failure and fix.**
* **F1.** Plain regex rules treated Gemini's answers to branded prompts 014, 022 and 025 as clean absences.
  In fact they described **Kaspr**, a different product.
* **Fix.** Lookalike detection in text and citation domains, plus an `entity_confusion` label.
* **Regression.** Test-split case G06 and a unit test.
* **F2.** The position parser ranked feature bullets. Restricting it to items that start with a product name
  cut 27 spurious "positions" to 6 verified ones.

**Largest risk.** The model-quality claims are **unverified**. No local GPU or approved key was available,
so the semantic labels in the shipped outputs (recommended, negative) come from the stub heuristic. Its
negative-label F1 on the test split is 0.57.
* **Firm:** mention, inclusion, entity-confusion, citation and position results are deterministic.
* **Provisional:** diagnosis D3 (negative characterisation), until `EVAL_MODE=local|live` runs.
* **Snapshot limits:** one capture per prompt and engine, and a 9-case test split.

**Deliberate omissions.**
* Opening cited pages: claim support stays unverified.
* Repeated-run variability.
* Approval expiry and concurrent-edit locking. Proposed instead: expire on rules or scoring version change;
  `If-Match` on the content hash.
* Restart-safe recovery of `pending` rows after a crash. Resume covers time budgets only.
* Running the test suite against Neon itself (supported via `KVIS_TEST_DATABASE_URL`, not run here).

**Questions before release.**
1. Is B2B SaaS in Kasparro's scope? This decides whether "primarily retail/CPG" is accurate or a misrepresentation.
2. Which third-party profiles does Kasparro control, for `sameAs`?
3. Can the hiring team approve a hosted key, or should a local model be used for the real-model run?
4. Who signs off the gold labels?
5. Which reviewers need access to the deployment?

**AI assistance.** I used Claude Code to write the code, tests, eval harness and docs, and to draft the gold
labels. Everything was run locally: 45 tests pass, the eval runs in one command, and the HTTP demo passes.
The gold labels must be re-checked by me before submission.

**Active time:** ____ h (fill in).
