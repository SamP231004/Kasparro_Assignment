"""Import and validate pack records into the database.

Validation follows schemas/input_contract.json plus cross-file checks. Invalid records are listed with
reasons and skipped; valid records are still imported (one bad record never erases the rest).

Duplicate policy (idempotent import):
* whole dataset with identical content hash  -> existing dataset returned, nothing written ("reused")
* response_id already stored, same record hash -> reused and linked to the new dataset
* response_id already stored, different content -> record rejected as DUPLICATE_ID_CONFLICT
* response_id repeated inside one upload        -> second occurrence rejected as DUPLICATE_IN_UPLOAD
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import CATEGORY_VERSION
from .config import PKG, Settings
from .db import DB, new_id, now_iso
from .errors import ApiError
from .rules import BRAND_RE, domain_of, is_lookalike_domain, is_owned_domain, normalize_url

ENGINES = {"aimode", "chatgpt", "gemini"}
CITATION_TYPES = {"inline_hyperlink", "sources_panel"}
MAX_RECORDS = {"prompts": 1000, "responses": 3000, "citations": 50000}


def record_hash(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_categories() -> dict:
    return json.loads((PKG / "config" / "categories_v1.json").read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> tuple[list[dict], list[dict]]:
    """Returns (records, parse_errors). A malformed line becomes an error, not an exception."""
    recs, errs = [], []
    with path.open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError("line is not a JSON object")
                recs.append(obj)
            except ValueError as exc:
                errs.append({"file": path.name, "line": n, "code": "MALFORMED_JSON", "reason": str(exc)[:200]})
    return recs, errs


def load_pack(pack_dir: str) -> dict:
    base = Path(pack_dir)
    out: dict = {"parse_errors": []}
    for key, rel in (("prompts", "data/prompts.jsonl"), ("responses", "data/responses.jsonl"),
                     ("citations", "data/citations.jsonl")):
        p = base / rel
        if not p.exists():
            raise ApiError(422, "PACK_FILE_MISSING", f"{rel} not found under PACK_DIR", {"path": str(p)})
        recs, errs = read_jsonl(p)
        out[key] = recs
        out["parse_errors"] += errs
    payloads = base / "provenance" / "provider_payloads.jsonl"
    out["payloads"] = read_jsonl(payloads)[0] if payloads.exists() else []
    return out


# ---------- per-record validation (mirrors schemas/input_contract.json) ----------

def _req_str(rec: dict, key: str, errs: list[str], min_len: int = 1) -> None:
    v = rec.get(key)
    if not isinstance(v, str) or len(v.strip()) < min_len:
        errs.append(f"{key}: required non-empty string")


def _opt_str(rec: dict, key: str, errs: list[str]) -> None:
    if key in rec and rec[key] is not None and not isinstance(rec[key], str):
        errs.append(f"{key}: must be string or null")


def validate_prompt(r: dict) -> list[str]:
    e: list[str] = []
    for k in ("prompt_id", "run_id", "text"):
        _req_str(r, k, e)
    return e


def validate_response(r: dict) -> list[str]:
    e: list[str] = []
    for k in ("response_id", "run_id", "prompt_id", "answer_text"):
        _req_str(r, k, e)
    if r.get("engine") not in ENGINES:
        e.append(f"engine: must be one of {sorted(ENGINES)}")
    if r.get("capture_status") != "captured":
        e.append("capture_status: must be 'captured'")
    for k in ("answer_markdown", "model_version", "provider_timestamp", "archive_stored_at",
              "engine_name", "capture_route", "provider_api_version", "provider_task_id"):
        _opt_str(r, k, e)
    if "settings" in r and r["settings"] is not None and not isinstance(r["settings"], dict):
        e.append("settings: must be an object")
    return e


def validate_citation(r: dict) -> list[str]:
    e: list[str] = []
    for k in ("citation_id", "response_id", "prompt_id", "url"):
        _req_str(r, k, e)
    if r.get("engine") not in ENGINES:
        e.append("engine: invalid")
    if not isinstance(r.get("order"), int) or isinstance(r.get("order"), bool):
        e.append("order: required integer")
    if r.get("citation_type") not in CITATION_TYPES:
        e.append(f"citation_type: must be one of {sorted(CITATION_TYPES)}")
    for k in ("domain", "title", "source_name", "publication_date"):
        _opt_str(r, k, e)
    return e


def import_records(db: DB, settings: Settings, payload: dict, actor: str, source: str) -> tuple[dict, int]:
    """Returns (body, http_status). Raises ApiError(422) when nothing valid can be imported."""
    prompts = payload.get("prompts") or []
    responses = payload.get("responses") or []
    citations = payload.get("citations") or []
    for key, recs in (("prompts", prompts), ("responses", responses), ("citations", citations)):
        if not isinstance(recs, list):
            raise ApiError(422, "INVALID_INPUT", f"'{key}' must be a list of objects")
        if len(recs) > MAX_RECORDS[key]:
            raise ApiError(413, "TOO_MANY_RECORDS", f"'{key}' exceeds {MAX_RECORDS[key]} records")
    if not responses:
        raise ApiError(422, "INVALID_INPUT", "No responses supplied")

    rejected: list[dict] = list(payload.get("parse_errors") or [])
    cats = load_categories()["map"]

    def reject(kind: str, rec: object, code: str, reasons: list[str] | str) -> None:
        ident = rec.get(f"{kind[:-1]}_id") if isinstance(rec, dict) else None
        rejected.append({"file": kind, "id": ident, "code": code,
                         "reason": reasons if isinstance(reasons, str) else "; ".join(reasons)})

    # ---- prompts
    good_prompts: dict[str, dict] = {}
    for r in prompts:
        if not isinstance(r, dict):
            reject("prompts", {}, "INVALID_RECORD", "not an object"); continue
        errs = validate_prompt(r)
        if errs:
            reject("prompts", r, "SCHEMA_VIOLATION", errs); continue
        if r["prompt_id"] in good_prompts:
            reject("prompts", r, "DUPLICATE_IN_UPLOAD", "prompt_id repeated"); continue
        good_prompts[r["prompt_id"]] = r
    known_prompt_ids = set(good_prompts) | {p["prompt_id"] for p in db.all("SELECT prompt_id FROM prompts")}

    # ---- responses
    good_resp: dict[str, dict] = {}
    seen_pair: set[tuple[str, str]] = set()
    for r in responses:
        if not isinstance(r, dict):
            reject("responses", {}, "INVALID_RECORD", "not an object"); continue
        errs = validate_response(r)
        if errs:
            reject("responses", r, "SCHEMA_VIOLATION", errs); continue
        if r["response_id"] in good_resp:
            reject("responses", r, "DUPLICATE_IN_UPLOAD", "response_id repeated in this upload"); continue
        if r["prompt_id"] not in known_prompt_ids:
            reject("responses", r, "ORPHAN_RECORD", "prompt_id not found"); continue
        pair = (r["prompt_id"], r["engine"])
        if pair in seen_pair:
            reject("responses", r, "DUPLICATE_IN_UPLOAD", "second response for same prompt+engine"); continue
        seen_pair.add(pair)
        good_resp[r["response_id"]] = r

    run_ids = {r["run_id"] for r in good_resp.values()}
    if len(run_ids) > 1:
        raise ApiError(422, "MIXED_RUNS", "A dataset must contain a single run_id", {"run_ids": sorted(run_ids)})

    # ---- dataset-level idempotency
    content_sha = hashlib.sha256("".join(sorted(
        record_hash(x) for x in [*good_prompts.values(), *good_resp.values(), *citations]
        if isinstance(x, dict))).encode()).hexdigest()
    existing = db.one("SELECT * FROM datasets WHERE content_sha256 = ?", (content_sha,))
    if existing:
        db.audit(actor, "analyst", "dataset.import", existing["dataset_id"], "reused")
        db.commit()
        return {**_dataset_view(existing), "reused": True}, 200

    dataset_id = new_id("ds")
    run_id = next(iter(run_ids)) if run_ids else None
    counts = {"prompts_new": 0, "prompts_reused": 0, "responses_new": 0, "responses_reused": 0,
              "citations_new": 0, "citations_reused": 0, "payloads": 0}

    db.execute("INSERT INTO datasets (dataset_id, run_id, content_sha256, source, imported_by, imported_at, "
               "counts_json, rejected_records_json) VALUES (?,?,?,?,?,?,?,?)",
               (dataset_id, run_id or "", content_sha, source, actor, now_iso(), "{}", "[]"))

    # Existing rows are read once and inserts are batched: a remote database (Neon) costs one network
    # round trip per statement, so per-row lookups would make the import take minutes.
    have_prompts = {r["prompt_id"]: r["record_sha256"] for r in db.all("SELECT prompt_id, record_sha256 FROM prompts")}
    have_resp = {r["response_id"]: r for r in db.all("SELECT response_id, record_sha256, prompt_id, engine FROM responses")}
    have_pair = {(r["prompt_id"], r["engine"]): rid for rid, r in have_resp.items()}
    have_cit = {r["citation_id"]: r["record_sha256"] for r in db.all("SELECT citation_id, record_sha256 FROM citations")}
    have_payload = {r["response_id"] for r in db.all("SELECT response_id FROM provider_payloads")}

    prompt_rows = []
    for r in good_prompts.values():
        h = record_hash(r)
        if r["prompt_id"] in have_prompts:
            if have_prompts[r["prompt_id"]] == h:
                counts["prompts_reused"] += 1
            else:
                reject("prompts", r, "DUPLICATE_ID_CONFLICT", "prompt_id exists with different content")
            continue
        prompt_rows.append((r["prompt_id"], r["run_id"], r["text"], int(bool(BRAND_RE.search(r["text"]))),
                            cats.get(r["prompt_id"]), CATEGORY_VERSION if r["prompt_id"] in cats else None, h,
                            dataset_id))
        counts["prompts_new"] += 1
    db.executemany("INSERT INTO prompts (prompt_id, run_id, text, is_branded, category, category_version, "
                   "record_sha256, first_dataset_id) VALUES (?,?,?,?,?,?,?,?)", prompt_rows)

    accepted_resp: set[str] = set()
    resp_rows = []
    for r in good_resp.values():
        h = record_hash(r)
        if r["response_id"] in have_resp:
            if have_resp[r["response_id"]]["record_sha256"] != h:
                reject("responses", r, "DUPLICATE_ID_CONFLICT",
                       "response_id already stored with different content; stored copy kept")
                continue
            counts["responses_reused"] += 1
        else:
            clash = have_pair.get((r["prompt_id"], r["engine"]))
            if clash:
                reject("responses", r, "DUPLICATE_ID_CONFLICT", f"prompt+engine already captured as {clash}")
                continue
            resp_rows.append(
                (r["response_id"], r["prompt_id"], r["run_id"], r["engine"], r.get("engine_name"),
                 r.get("model_version"), r["answer_text"], r.get("answer_markdown"), r["capture_status"],
                 r.get("provider_timestamp"), r.get("archive_stored_at"),
                 json.dumps(r["settings"], ensure_ascii=False) if r.get("settings") is not None else None,
                 r.get("capture_route"), r.get("provider_api_version"), r.get("provider_task_id"), h, dataset_id))
            counts["responses_new"] += 1
        accepted_resp.add(r["response_id"])

    if not accepted_resp:
        db.rollback()
        raise ApiError(422, "NO_VALID_RECORDS", "No response could be imported", {"rejected": rejected[:200]})
    db.executemany(
        "INSERT INTO responses (response_id, prompt_id, run_id, engine, engine_name, model_version, "
        "answer_text, answer_markdown, capture_status, provider_timestamp, archive_stored_at, "
        "settings_json, capture_route, provider_api_version, provider_task_id, record_sha256, "
        "first_dataset_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", resp_rows)
    db.executemany("INSERT INTO dataset_responses (dataset_id, response_id) VALUES (?,?)",
                   [(dataset_id, rid) for rid in sorted(accepted_resp)])

    seen_cit: set[str] = set()
    cit_rows = []
    for c in citations:
        if not isinstance(c, dict):
            reject("citations", {}, "INVALID_RECORD", "not an object"); continue
        errs = validate_citation(c)
        if errs:
            reject("citations", c, "SCHEMA_VIOLATION", errs); continue
        if c["citation_id"] in seen_cit:
            reject("citations", c, "DUPLICATE_IN_UPLOAD", "citation_id repeated"); continue
        seen_cit.add(c["citation_id"])
        if c["response_id"] not in accepted_resp:
            reject("citations", c, "ORPHAN_RECORD", "response_id not imported"); continue
        h = record_hash(c)
        if c["citation_id"] in have_cit:
            if have_cit[c["citation_id"]] == h:
                counts["citations_reused"] += 1
            else:
                reject("citations", c, "DUPLICATE_ID_CONFLICT", "citation_id exists with different content")
            continue
        dom = domain_of(c["url"], c.get("domain"))
        cit_rows.append(
            (c["citation_id"], c["response_id"], c["prompt_id"], c["engine"], c["order"], c["citation_type"],
             c["url"], normalize_url(c["url"]), c.get("domain"), c.get("title"), c.get("source_name"),
             c.get("publication_date"), int(is_owned_domain(dom)),
             int("kasparro" in c["url"].lower() and not is_owned_domain(dom)),
             int(is_lookalike_domain(dom)), h))
        counts["citations_new"] += 1
    db.executemany(
        "INSERT INTO citations (citation_id, response_id, prompt_id, engine, ord, citation_type, url, "
        "url_normalized, domain, title, source_name, publication_date, is_owned, url_mentions_brand, "
        "is_lookalike, record_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", cit_rows)

    payload_rows = []
    for p in payload.get("payloads") or []:
        rid = p.get("response_id") if isinstance(p, dict) else None
        if rid in accepted_resp and rid not in have_payload:
            have_payload.add(rid)
            payload_rows.append((rid, json.dumps(p, ensure_ascii=False)))
    db.executemany("INSERT INTO provider_payloads (response_id, payload_json) VALUES (?,?)", payload_rows)
    counts["payloads"] = len(payload_rows)

    counts["responses_in_dataset"] = len(accepted_resp)
    counts["rejected"] = len(rejected)
    db.execute("UPDATE datasets SET counts_json = ?, rejected_records_json = ? WHERE dataset_id = ?",
               (json.dumps(counts), json.dumps(rejected[:500], ensure_ascii=False), dataset_id))
    db.audit(actor, "analyst", "dataset.import", dataset_id, "created", {"counts": counts})
    db.commit()
    row = db.one("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,))
    return {**_dataset_view(row), "reused": False}, 201


def _dataset_view(row: dict) -> dict:
    return {"dataset_id": row["dataset_id"], "run_id": row["run_id"], "source": row["source"],
            "content_sha256": row["content_sha256"], "imported_by": row["imported_by"],
            "imported_at": row["imported_at"], "counts": json.loads(row["counts_json"]),
            "rejected_records": json.loads(row["rejected_records_json"])}


def get_dataset(db: DB, dataset_id: str) -> dict | None:
    row = db.one("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,))
    return _dataset_view(row) if row else None
