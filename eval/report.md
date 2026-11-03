# Evaluation report

- Generated: 2026-11-03T04:50:22+00:00
- Execution mode: **stub** (model `stub-heuristic-v1`); model-quality results: **UNVERIFIED: stub/replay mode demonstrates mechanics only; rerun with EVAL_MODE=local or live**
- Gold set: `gold_v1` (eval/gold/v1/cases.json); reviewed_by: NOT YET SIGNED OFF
- Rules: `rules_v2`. Grader: deterministic (eval/grader.py); no model grades model output.

## dev split (5 cases: G01, G02, G03, G04, G05)

### baseline
Status counts: {'ok': 5}

| label | support | TP | FP | FN | precision | recall | F1 | agreement |
|---|---|---|---|---|---|---|---|---|
| mentioned | 3 | 3 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |
| recommended | 0 | 0 | 2 | 0 | 0.0 | – | 0.0 | 0.6 |
| negative | 1 | 0 | 1 | 1 | 0.0 | 0.0 | 0.0 | 0.6 |
| entity_confusion | 1 | 0 | 0 | 1 | – | 0.0 | 0.0 | 0.8 |

Competitor Jaccard (mean): 0.943 · Position exact: 5/5 · Evidence supported: 3/3

Errors: G01.recommended gold=0 pred=1; G01.negative gold=1 pred=0; G02.recommended gold=0 pred=1; G02.negative gold=0 pred=1; G05.entity_confusion gold=1 pred=0

### pipeline
Status counts: {'ok': 5}

| label | support | TP | FP | FN | precision | recall | F1 | agreement |
|---|---|---|---|---|---|---|---|---|
| mentioned | 3 | 3 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |
| recommended | 0 | 0 | 1 | 0 | 0.0 | – | 0.0 | 0.8 |
| negative | 1 | 0 | 1 | 1 | 0.0 | 0.0 | 0.0 | 0.6 |
| entity_confusion | 1 | 1 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |

Competitor Jaccard (mean): 0.943 · Position exact: 5/5 · Evidence supported: 3/3

Errors: G01.negative gold=1 pred=0; G02.recommended gold=0 pred=1; G02.negative gold=0 pred=1

## test split (9 cases: G06, G07, G08, G09, G10, G11, G12, S1, S2)

### baseline
Status counts: {'ok': 9}

| label | support | TP | FP | FN | precision | recall | F1 | agreement |
|---|---|---|---|---|---|---|---|---|
| mentioned | 6 | 6 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |
| recommended | 0 | 0 | 3 | 0 | 0.0 | – | 0.0 | 0.667 |
| negative | 4 | 3 | 2 | 1 | 0.6 | 0.75 | 0.667 | 0.667 |
| entity_confusion | 1 | 0 | 0 | 1 | – | 0.0 | 0.0 | 0.889 |

Competitor Jaccard (mean): 0.877 · Position exact: 8/9 · Evidence supported: 7/8 · unsupported: [{'case_id': 'G07', 'label': 'negative', 'gold_value': 1}]

Errors: G06.entity_confusion gold=1 pred=0; G07.recommended gold=0 pred=1; G08.negative gold=0 pred=1; G12.negative gold=0 pred=1; S1.recommended gold=0 pred=1; S1.negative gold=1 pred=0; S2.recommended gold=0 pred=1

### pipeline
Status counts: {'ok': 9}

| label | support | TP | FP | FN | precision | recall | F1 | agreement |
|---|---|---|---|---|---|---|---|---|
| mentioned | 6 | 6 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |
| recommended | 0 | 0 | 2 | 0 | 0.0 | – | 0.0 | 0.778 |
| negative | 4 | 2 | 1 | 2 | 0.667 | 0.5 | 0.571 | 0.667 |
| entity_confusion | 1 | 1 | 0 | 0 | 1.0 | 1.0 | 1.0 | 1.0 |

Competitor Jaccard (mean): 0.877 · Position exact: 9/9 · Evidence supported: 5/6 · unsupported: [{'case_id': 'S1', 'label': 'negative', 'gold_value': 1}]

Errors: G07.recommended gold=0 pred=1; G07.negative gold=1 pred=0; G09.negative gold=1 pred=0; G12.negative gold=0 pred=1; S1.recommended gold=0 pred=1

## Failure F1 → diagnosis → fix → regression

**Failure.** With rules_v1 (plain `\bkasparro\b` matching, no lookalike handling), Gemini's answers to branded prompts 014/022/025 contain no 'Kasparro', so they short-circuit to a clean *absent* without any model call. That hides that the engine answered about **Kaspr**, a different product, and makes Gemini look like it merely omitted Kasparro.

**Diagnosis.** The absence rule assumed 'no brand string' means 'not about the brand'. Branded prompts break that assumption.

**Change.** rules_v2 adds lookalike-entity detection in text and citation domains (Kaspr, Kasper, getkasper.ai, Kaspersky…), routes such answers to the model step, adds the `entity_confusion` label, and scores a confused answer as 0 rather than as absent.

| case | split | gold confusion | rules_v1 | rules_v2 |
|---|---|---|---|---|
| G05 | dev | 1 | {'status': 'ok', 'mentioned': 0, 'entity_confusion': 0} | {'status': 'ok', 'mentioned': 0, 'entity_confusion': 1} |
| G06 | test | 1 | {'status': 'ok', 'mentioned': 0, 'entity_confusion': 0} | {'status': 'ok', 'mentioned': 0, 'entity_confusion': 1} |

Regression: G06 (test split, never used for tuning) and `tests/test_rules.py::test_regression_F1_kaspr_answer_is_not_a_clean_absence`.

A second real failure (F2) found while building: the first position parser counted any bullet that mentioned Kasparro as a ranked item (27 'positions' across the run, most of them feature bullets). Fix: an item counts only if it *starts with* a product name; result 6 positions, spot-checked. Regression: `tests/test_rules.py::test_position_prose_has_no_rank`.

## End-to-end counts (all 150 responses)

- Mode stub: status `completed`, counts {'eligible': 150, 'ok': 150, 'needs_review': 0, 'failed': 0, 'skipped': 0, 'pending': 0}
- Stub with injected failures: status `completed_with_failures`, counts {'eligible': 150, 'ok': 147, 'needs_review': 0, 'failed': 3, 'skipped': 0, 'pending': 0}; branded denominator {'eligible': 75, 'valid': 72, 'failed': 3, 'needs_review': 0} (failed responses excluded from n, not scored 0)

## Diagnostic and remedy support checks

- Generated report: 9 evidence items checked, issues: none
- Planted unsupported claim + incorrect evidence + orphan remedy: caught = **True**; issues: DX:unsupported_claim; DX:unsupported_claim; DX:excerpt_mismatch; D9:remedy_without_diagnostic; RX:missing_validation

## Deterministic score verification

Visibility index recomputed by an independent implementation in eval/grader.py:

- branded: stored 57.13 vs recomputed 57.13 → match
- unbranded: stored 0.0 vs recomputed 0.0 → match

Hand-computed score cases live in `tests/test_scoring.py`.

## Limits

- 12 real + 2 synthetic cases; the test split has 9 cases, so one error moves a metric a lot. No confidence intervals on P/R.
- One labeller; the draft labels were prepared with an AI assistant and need the candidate's sign-off (`reviewed_by`).
- In stub mode the 'pipeline' is a heuristic stand-in; its numbers say nothing about a real model.
- Evidence support checks that a quote exists and overlaps the gold span or sentence. It does not judge whether the quote *means* what the label says, and nothing here opens cited web pages.
- One capture per prompt and engine: no repeated-run variability study.
