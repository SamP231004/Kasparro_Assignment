-- Portable DDL: runs unchanged on SQLite (local/tests) and Postgres (Neon).
-- IDs are application-generated TEXT, booleans INTEGER 0/1, JSON stored as TEXT, times ISO-8601 TEXT.
-- NULL always means "unknown / not recorded"; it is never rewritten to false or zero.

-- ---------- archived inputs (immutable once imported) ----------
CREATE TABLE IF NOT EXISTS datasets (
  dataset_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  content_sha256 TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL,
  imported_by TEXT NOT NULL,
  imported_at TEXT NOT NULL,
  counts_json TEXT NOT NULL,
  rejected_records_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prompts (
  prompt_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  text TEXT NOT NULL,
  is_branded INTEGER NOT NULL,
  category TEXT,
  category_version TEXT,
  record_sha256 TEXT NOT NULL,
  first_dataset_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS responses (
  response_id TEXT PRIMARY KEY,
  prompt_id TEXT NOT NULL REFERENCES prompts(prompt_id),
  run_id TEXT NOT NULL,
  engine TEXT NOT NULL CHECK (engine IN ('aimode','chatgpt','gemini')),
  engine_name TEXT,
  model_version TEXT,
  answer_text TEXT NOT NULL,
  answer_markdown TEXT,
  capture_status TEXT NOT NULL,
  provider_timestamp TEXT,
  archive_stored_at TEXT,
  settings_json TEXT,
  capture_route TEXT,
  provider_api_version TEXT,
  provider_task_id TEXT,
  record_sha256 TEXT NOT NULL,
  first_dataset_id TEXT NOT NULL,
  UNIQUE (prompt_id, engine)
);

-- which responses belong to which dataset (a response can be reused by a later dataset)
CREATE TABLE IF NOT EXISTS dataset_responses (
  dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
  response_id TEXT NOT NULL REFERENCES responses(response_id),
  PRIMARY KEY (dataset_id, response_id)
);

CREATE TABLE IF NOT EXISTS citations (
  citation_id TEXT PRIMARY KEY,
  response_id TEXT NOT NULL REFERENCES responses(response_id),
  prompt_id TEXT,
  engine TEXT,
  ord INTEGER,
  citation_type TEXT,
  url TEXT NOT NULL,
  url_normalized TEXT NOT NULL,
  domain TEXT,
  title TEXT,
  source_name TEXT,
  publication_date TEXT,
  is_owned INTEGER NOT NULL,          -- domain is kasparro.com or a subdomain
  url_mentions_brand INTEGER NOT NULL, -- third-party URL containing "kasparro" (job ads, listings...)
  is_lookalike INTEGER NOT NULL,      -- kaspr.io, getkasper.ai, kaspersky... (different entities)
  record_sha256 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_payloads (
  response_id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL
);

-- ---------- analysis ----------
CREATE TABLE IF NOT EXISTS analysis_runs (
  analysis_id TEXT PRIMARY KEY,
  dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
  status TEXT NOT NULL,              -- partial | completed | completed_with_failures
  llm_mode TEXT NOT NULL,
  model_id TEXT,
  prompt_template_version TEXT NOT NULL,
  rules_version TEXT NOT NULL,
  scoring_version TEXT NOT NULL,
  category_version TEXT NOT NULL,
  config_sha256 TEXT NOT NULL,
  idempotency_key TEXT UNIQUE,
  counts_json TEXT,
  scores_json TEXT,
  llm_calls_made INTEGER NOT NULL,
  llm_call_budget INTEGER NOT NULL,
  cost_usd DOUBLE PRECISION NOT NULL,
  started_by TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT
);

CREATE TABLE IF NOT EXISTS response_results (
  analysis_id TEXT NOT NULL REFERENCES analysis_runs(analysis_id),
  response_id TEXT NOT NULL REFERENCES responses(response_id),
  status TEXT NOT NULL,              -- pending | ok | needs_review | failed | skipped
  failure_code TEXT,
  failure_detail TEXT,
  decided_by TEXT,                   -- rules | llm+rules
  mentioned INTEGER,
  recommended INTEGER,
  negative INTEGER,
  entity_confusion INTEGER,
  negative_types_json TEXT,
  confused_with TEXT,
  competitors_json TEXT,
  kasparro_position INTEGER,
  position_basis TEXT,
  list_size INTEGER,
  owned_citation_count INTEGER,
  citation_count_occ INTEGER,
  citation_count_unique INTEGER,
  rule_signals_json TEXT,
  llm_output_json TEXT,
  components_json TEXT,
  score DOUBLE PRECISION,
  review_reasons_json TEXT,
  updated_at TEXT,
  PRIMARY KEY (analysis_id, response_id)
);

CREATE TABLE IF NOT EXISTS evidence_spans (
  span_id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL,
  response_id TEXT NOT NULL,
  label TEXT NOT NULL,
  source_field TEXT NOT NULL,
  char_start INTEGER,
  char_end INTEGER,
  quote TEXT NOT NULL,
  verified INTEGER NOT NULL,
  origin TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
  call_id TEXT PRIMARY KEY,
  analysis_id TEXT,
  response_id TEXT,
  attempt INTEGER NOT NULL,
  mode TEXT NOT NULL,                -- live | local | replay | stub
  model_id TEXT,
  prompt_sha256 TEXT,
  latency_ms INTEGER,
  input_tokens INTEGER,
  output_tokens INTEGER,
  cost_usd DOUBLE PRECISION,
  outcome TEXT NOT NULL,             -- ok | timeout | empty_output | malformed_output | error | replay_miss
  error TEXT,
  created_at TEXT NOT NULL
);

-- ---------- review ----------
CREATE TABLE IF NOT EXISTS reports (
  report_id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL REFERENCES analysis_runs(analysis_id),
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_versions (
  version_id TEXT PRIMARY KEY,
  report_id TEXT NOT NULL REFERENCES reports(report_id),
  version_no INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('draft','submitted','approved','rejected')),
  content_json TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  parent_version_id TEXT,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  submitted_by TEXT,
  submitted_at TEXT,
  UNIQUE (report_id, version_no)
);

CREATE TABLE IF NOT EXISTS review_decisions (
  decision_id TEXT PRIMARY KEY,
  version_id TEXT NOT NULL UNIQUE REFERENCES report_versions(version_id),
  decision TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
  reviewer TEXT NOT NULL,
  comment TEXT NOT NULL,
  content_sha256_at_decision TEXT NOT NULL,
  decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exports (
  export_id TEXT PRIMARY KEY,
  version_id TEXT NOT NULL REFERENCES report_versions(version_id),
  exported_by TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  superseded INTEGER NOT NULL,
  exported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
  audit_id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  actor TEXT,
  role TEXT,
  action TEXT NOT NULL,
  target TEXT,
  outcome TEXT NOT NULL,
  detail_json TEXT
);

CREATE INDEX IF NOT EXISTS ix_citations_response ON citations(response_id);
CREATE INDEX IF NOT EXISTS ix_results_status ON response_results(analysis_id, status);
CREATE INDEX IF NOT EXISTS ix_evidence_resp ON evidence_spans(analysis_id, response_id);
CREATE INDEX IF NOT EXISTS ix_calls_analysis ON llm_calls(analysis_id);
