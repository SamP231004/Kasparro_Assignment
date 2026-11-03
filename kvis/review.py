"""Report versions, review decisions and export permission.

States per version: draft -> submitted -> approved | rejected.
* PATCH on a draft edits it in place. PATCH when the latest version is submitted/approved/rejected
  creates draft v(n+1) from the latest content; earlier versions are never modified.
* A version gets at most one decision, and only while it is submitted.
* Export (no version_no) needs the LATEST version approved, and its content hash must equal the hash
  recorded at approval. An older approved version can be exported only by naming it (?version_no=N),
  and is labelled superseded. "Stale" is computed: an approved version with a newer version after it.
* A review never times out into approval; an overdue review is only flagged.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

from .auth import Identity
from .db import DB, new_id, now_iso
from .errors import ApiError, conflict, not_found
from .report_builder import build_report_content

EDITABLE = {"title", "summary", "notes", "diagnostics", "remedies"}
REVIEW_SLA_S = int(os.environ.get("REVIEW_SLA_S", 7 * 24 * 3600))


def content_hash(content: dict) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _versions(db: DB, report_id: str) -> list[dict]:
    return db.all("SELECT * FROM report_versions WHERE report_id = ? ORDER BY version_no", (report_id,))


def _report_or_404(db: DB, report_id: str) -> dict:
    rep = db.one("SELECT * FROM reports WHERE report_id = ?", (report_id,))
    if not rep:
        raise not_found("report", report_id)
    return rep


def _deny(db: DB, who: Identity, action: str, target: str, err: ApiError) -> ApiError:
    db.rollback()
    db.audit(who.actor, who.role, action, target, f"denied:{err.code}", err.details)
    db.commit()
    return err


def create_report(db: DB, who: Identity, analysis_id: str) -> dict:
    run = db.one("SELECT status FROM analysis_runs WHERE analysis_id = ?", (analysis_id,))
    if not run:
        raise not_found("analysis", analysis_id)
    if run["status"] == "partial":
        raise conflict("ANALYSIS_NOT_FINISHED", "Finish the analysis before creating a report",
                       next=f"POST /api/analyses/{analysis_id}/continue")
    content = build_report_content(db, analysis_id)
    rid, ts = new_id("rp"), now_iso()
    db.execute("INSERT INTO reports (report_id, analysis_id, created_by, created_at) VALUES (?,?,?,?)",
               (rid, analysis_id, who.actor, ts))
    _insert_version(db, rid, 1, content, None, who, ts)
    db.audit(who.actor, who.role, "report.create", rid, "created")
    db.commit()
    return get_report(db, rid)


def _insert_version(db: DB, report_id: str, no: int, content: dict, parent: str | None, who: Identity, ts: str) -> None:
    db.execute(
        "INSERT INTO report_versions (version_id, report_id, version_no, state, content_json, content_sha256, "
        "parent_version_id, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (new_id("rv"), report_id, no, "draft", json.dumps(content, ensure_ascii=False), content_hash(content),
         parent, who.actor, ts, ts))


def _version_view(db: DB, v: dict, latest_no: int) -> dict:
    d = db.one("SELECT decision, reviewer, comment, decided_at, content_sha256_at_decision FROM review_decisions "
               "WHERE version_id = ?", (v["version_id"],))
    out = {"version_no": v["version_no"], "state": v["state"], "content_sha256": v["content_sha256"],
           "parent_version_id": v["parent_version_id"], "created_by": v["created_by"], "created_at": v["created_at"],
           "updated_at": v["updated_at"], "submitted_by": v["submitted_by"], "submitted_at": v["submitted_at"],
           "decision": d, "is_latest": v["version_no"] == latest_no,
           "stale": v["state"] == "approved" and v["version_no"] < latest_no}
    if v["state"] == "submitted" and v["submitted_at"]:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(v["submitted_at"])).total_seconds()
        out["review_overdue"] = age > REVIEW_SLA_S
    return out


def get_report(db: DB, report_id: str, version_no: int | None = None) -> dict:
    rep = _report_or_404(db, report_id)
    vs = _versions(db, report_id)
    latest = vs[-1]
    shown = latest if version_no is None else next((v for v in vs if v["version_no"] == version_no), None)
    if shown is None:
        raise not_found("report version", f"{report_id} v{version_no}")
    return {"report_id": report_id, "analysis_id": rep["analysis_id"], "created_by": rep["created_by"],
            "latest_version_no": latest["version_no"],
            "versions": [_version_view(db, v, latest["version_no"]) for v in vs],
            "shown_version_no": shown["version_no"], "shown_state": shown["state"],
            "content": json.loads(shown["content_json"])}


def _check_evidence_ids(db: DB, analysis_id: str, patch: dict) -> None:
    ids = {e["response_id"] for d in patch.get("diagnostics") or [] for e in d.get("evidence", [])}
    ids |= {i for r in patch.get("remedies") or [] for i in r.get("supporting_evidence", [])}
    if not ids:
        return
    marks = ",".join("?" for _ in ids)
    found = {r["response_id"] for r in db.all(
        f"SELECT response_id FROM response_results WHERE analysis_id = ? AND response_id IN ({marks})",
        [analysis_id, *ids])}
    missing = sorted(ids - found)
    if missing:
        raise ApiError(422, "UNKNOWN_EVIDENCE", "Evidence references responses outside this analysis",
                       {"response_ids": missing})


def patch_report(db: DB, who: Identity, report_id: str, patch: dict) -> dict:
    rep = _report_or_404(db, report_id)
    bad = set(patch) - EDITABLE
    if bad:
        raise ApiError(422, "READ_ONLY_FIELDS", "Only these fields can be edited", {"editable": sorted(EDITABLE),
                                                                                  "rejected": sorted(bad)})
    _check_evidence_ids(db, rep["analysis_id"], patch)
    latest = _versions(db, report_id)[-1]
    content = json.loads(latest["content_json"]) | patch
    ts = now_iso()
    if latest["state"] == "draft":
        db.execute("UPDATE report_versions SET content_json = ?, content_sha256 = ?, updated_at = ? "
                   "WHERE version_id = ? AND state = 'draft'",
                   (json.dumps(content, ensure_ascii=False), content_hash(content), ts, latest["version_id"]))
        action = "edited_in_place"
    else:
        _insert_version(db, report_id, latest["version_no"] + 1, content, latest["version_id"], who, ts)
        action = f"new_draft_from_{latest['state']}"
    db.audit(who.actor, who.role, "report.patch", report_id, action, {"fields": sorted(patch)})
    db.commit()
    return get_report(db, report_id) | {"edit_effect": action}


def submit_report(db: DB, who: Identity, report_id: str) -> dict:
    _report_or_404(db, report_id)
    latest = _versions(db, report_id)[-1]
    if latest["state"] != "draft":
        raise _deny(db, who, "report.submit", report_id, conflict(
            "INVALID_STATE", f"Latest version v{latest['version_no']} is {latest['state']}; only a draft can be submitted",
            version_no=latest["version_no"], state=latest["state"]))
    content = json.loads(latest["content_json"])
    if not content.get("diagnostics") or not content.get("remedies"):
        raise ApiError(422, "INCOMPLETE_REPORT", "A report needs diagnostics and remedies before review")
    h = content_hash(content)
    db.execute("UPDATE report_versions SET state = 'submitted', content_sha256 = ?, submitted_by = ?, "
               "submitted_at = ? WHERE version_id = ? AND state = 'draft'",
               (h, who.actor, now_iso(), latest["version_id"]))
    db.audit(who.actor, who.role, "report.submit", report_id, "submitted", {"version_no": latest["version_no"]})
    db.commit()
    return get_report(db, report_id)


def decide(db: DB, who: Identity, report_id: str, version_no: int, decision: str, comment: str) -> dict:
    _report_or_404(db, report_id)
    v = db.one("SELECT * FROM report_versions WHERE report_id = ? AND version_no = ?", (report_id, version_no))
    if not v:
        raise not_found("report version", f"{report_id} v{version_no}")
    if v["state"] != "submitted":
        raise _deny(db, who, "report.decision", report_id, conflict(
            "INVALID_STATE", f"v{version_no} is {v['state']}; only a submitted version can be decided",
            version_no=version_no, state=v["state"]))
    if v["submitted_by"] == who.actor:
        raise _deny(db, who, "report.decision", report_id,
                    ApiError(403, "SELF_REVIEW", "The submitter cannot review their own version"))
    actual = content_hash(json.loads(v["content_json"]))
    if actual != v["content_sha256"]:
        raise _deny(db, who, "report.decision", report_id,
                    conflict("INTEGRITY_ERROR", "Stored content does not match the submitted hash"))
    db.execute("INSERT INTO review_decisions (decision_id, version_id, decision, reviewer, comment, "
               "content_sha256_at_decision, decided_at) VALUES (?,?,?,?,?,?,?)",
               (new_id("dc"), v["version_id"], decision, who.actor, comment, actual, now_iso()))
    db.execute("UPDATE report_versions SET state = ? WHERE version_id = ? AND state = 'submitted'",
               (decision, v["version_id"]))
    db.audit(who.actor, who.role, "report.decision", report_id, decision, {"version_no": version_no})
    db.commit()
    return get_report(db, report_id, version_no)


def export_report(db: DB, who: Identity, report_id: str, version_no: int | None) -> dict:
    _report_or_404(db, report_id)
    vs = _versions(db, report_id)
    latest = vs[-1]
    if version_no is None:
        target = latest
    else:
        target = next((v for v in vs if v["version_no"] == version_no), None)
        if target is None:
            raise not_found("report version", f"{report_id} v{version_no}")
    if target["state"] != "approved":
        if target["state"] == "rejected":
            err = conflict("EXPORT_REJECTED", f"v{target['version_no']} was rejected by review",
                           version_no=target["version_no"])
        else:
            older = [v["version_no"] for v in vs if v["state"] == "approved" and v["version_no"] < target["version_no"]]
            if version_no is None and older:
                err = conflict("EXPORT_STALE",
                               f"Latest v{target['version_no']} is {target['state']}; the approval of v{older[-1]} "
                               f"does not cover later edits", latest_version_no=target["version_no"],
                               approved_version_no=older[-1],
                               hint=f"export the approved immutable version with ?version_no={older[-1]}")
            else:
                err = conflict("EXPORT_NOT_APPROVED", f"v{target['version_no']} is {target['state']}, not approved",
                               version_no=target["version_no"], state=target["state"])
        raise _deny(db, who, "report.export", report_id, err)
    dec = db.one("SELECT * FROM review_decisions WHERE version_id = ?", (target["version_id"],))
    actual = content_hash(json.loads(target["content_json"]))
    if not dec or dec["decision"] != "approved" or dec["content_sha256_at_decision"] != actual \
            or target["content_sha256"] != actual:
        raise _deny(db, who, "report.export", report_id,
                    conflict("INTEGRITY_ERROR", "Content changed after approval; a new review is required"))
    superseded = target["version_no"] < latest["version_no"]
    db.execute("INSERT INTO exports (export_id, version_id, exported_by, content_sha256, superseded, exported_at) "
               "VALUES (?,?,?,?,?,?)", (new_id("ex"), target["version_id"], who.actor, actual, int(superseded), now_iso()))
    db.audit(who.actor, who.role, "report.export", report_id, "exported",
             {"version_no": target["version_no"], "superseded": superseded})
    db.commit()
    content = json.loads(target["content_json"])
    return {"report_id": report_id, "version_no": target["version_no"], "superseded": superseded,
            "latest_version_no": latest["version_no"], "content_sha256": actual,
            "approval": {"reviewer": dec["reviewer"], "comment": dec["comment"], "decided_at": dec["decided_at"]},
            "execution_mode": content.get("meta", {}).get("execution_mode"),
            "model_quality_verified": content.get("meta", {}).get("model_quality_verified"),
            "exported_by": who.actor, "exported_at": now_iso(), "report": content}
