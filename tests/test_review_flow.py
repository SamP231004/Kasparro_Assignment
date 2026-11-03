"""Wrong role, rejection blocking export, edit-after-approval requiring a new review, integrity."""
import json

import pytest

from conftest import ANALYST, REVIEWER, finished_analysis, import_pack
from kvis.db import connect


@pytest.fixture
def report(client):
    ds = import_pack(client)
    a = finished_analysis(client, ds)
    r = client.post("/reports", json={"analysis_id": a["analysis_id"]}, headers=ANALYST)
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["content"]["diagnostics"]) == 3 and len(body["content"]["remedies"]) == 3
    return body["report_id"]


def submit(c, rid):
    r = c.post(f"/reports/{rid}/submit", headers=ANALYST)
    assert r.status_code == 200, r.text
    return r.json()["latest_version_no"]


def decide(c, rid, v, decision, headers=REVIEWER, comment="checked evidence"):
    return c.post(f"/reports/{rid}/decision", json={"version_no": v, "decision": decision, "comment": comment},
                  headers=headers)


def test_authentication_required(client):
    assert client.get("/datasets").status_code == 401
    assert client.get("/datasets", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/health").status_code == 200


def test_password_login_maps_to_configured_identity(client, make_client):
    r = client.post("/auth/login", json={"username": "Reviewer", "password": "r-pass"})
    assert r.status_code == 200 and r.json()["role"] == "reviewer" and r.json()["token"] == "test-reviewer"
    assert client.get("/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()["role"] == "reviewer"
    for bad in ({"username": "reviewer", "password": "nope"}, {"username": "ghost", "password": "r-pass"}):
        r = client.post("/auth/login", json=bad)
        assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    # a caller cannot pick its role at login
    assert client.post("/auth/login", json={"username": "analyst", "password": "a-pass",
                                            "role": "reviewer"}).status_code == 422
    assert client.get("/auth/demo").json() == {"enabled": False, "accounts": []}
    demo = make_client(demo_login=True).get("/auth/demo").json()
    assert demo["enabled"] and {a["role"] for a in demo["accounts"]} == {"analyst", "reviewer"}


def test_wrong_role_denied_and_audited(client, report):
    v = submit(client, report)
    r = decide(client, report, v, "approved", headers=ANALYST)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN_ROLE"
    # reviewer cannot import, analyse, edit or submit
    assert client.post("/datasets", json={"source": "pack"}, headers=REVIEWER).status_code == 403
    assert client.patch(f"/reports/{report}", json={"notes": "x"}, headers=REVIEWER).status_code == 403
    assert client.post(f"/reports/{report}/submit", headers=REVIEWER).status_code == 403
    # a caller-supplied role/actor is not authorisation; it is rejected outright
    r = client.post(f"/reports/{report}/decision", headers=ANALYST,
                    json={"version_no": v, "decision": "approved", "comment": "x", "role": "reviewer"})
    assert r.status_code == 422
    audit = client.get("/audit", headers=REVIEWER).json()
    assert any(a["action"] == "report.decision" and a["outcome"] == "denied:FORBIDDEN_ROLE" for a in audit)
    # the version is still awaiting review
    assert client.get(f"/reports/{report}", headers=ANALYST).json()["shown_state"] == "submitted"


def test_unapproved_versions_cannot_export(client, report):
    r = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert r.status_code == 409 and r.json()["error"]["code"] == "EXPORT_NOT_APPROVED"  # draft
    submit(client, report)
    r = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert r.status_code == 409 and r.json()["error"]["code"] == "EXPORT_NOT_APPROVED"  # submitted


def test_rejection_blocks_export(client, report):
    v = submit(client, report)
    assert decide(client, report, v, "rejected", comment="D2 evidence is a job ad, not a review").status_code == 200
    for url in (f"/reports/{report}/export", f"/reports/{report}/export?version_no={v}"):
        r = client.get(url, headers=ANALYST)
        assert r.status_code == 409 and r.json()["error"]["code"] == "EXPORT_REJECTED"
    # a rejected version cannot be re-decided or resubmitted as-is
    assert decide(client, report, v, "approved").status_code == 409
    assert client.post(f"/reports/{report}/submit", headers=ANALYST).status_code == 409
    # the fix path: edit creates a new draft that needs its own review
    r = client.patch(f"/reports/{report}", json={"notes": "replaced D2 evidence"}, headers=ANALYST)
    assert r.json()["edit_effect"] == "new_draft_from_rejected" and r.json()["latest_version_no"] == v + 1


def test_edit_after_approval_requires_new_review(client, report):
    v1 = submit(client, report)
    assert decide(client, report, v1, "approved").status_code == 200
    ok = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert ok.status_code == 200 and ok.json()["version_no"] == v1 and ok.json()["superseded"] is False
    h1 = ok.json()["content_sha256"]

    r = client.patch(f"/reports/{report}", json={"summary": "edited after approval"}, headers=ANALYST)
    assert r.status_code == 200 and r.json()["edit_effect"] == "new_draft_from_approved"
    v2 = r.json()["latest_version_no"]
    assert v2 == v1 + 1

    stale = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "EXPORT_STALE"
    assert stale.json()["error"]["details"]["approved_version_no"] == v1

    old = client.get(f"/reports/{report}/export?version_no={v1}", headers=ANALYST)
    assert old.status_code == 200 and old.json()["superseded"] is True and old.json()["content_sha256"] == h1
    assert old.json()["report"].get("summary") == ""  # the approved content, not the edit

    submit(client, report)
    stale2 = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert stale2.json()["error"]["code"] == "EXPORT_STALE"
    assert decide(client, report, v2, "approved").status_code == 200
    new = client.get(f"/reports/{report}/export", headers=REVIEWER)
    assert new.status_code == 200 and new.json()["version_no"] == v2 and new.json()["superseded"] is False
    assert new.json()["report"]["summary"] == "edited after approval"


def test_draft_edits_in_place_and_decision_rules(client, report):
    r = client.patch(f"/reports/{report}", json={"notes": "a"}, headers=ANALYST)
    assert r.json()["edit_effect"] == "edited_in_place" and r.json()["latest_version_no"] == 1
    assert decide(client, report, 1, "approved").status_code == 409          # draft cannot be decided
    v = submit(client, report)
    assert decide(client, report, v, "approved").status_code == 200
    assert decide(client, report, v, "rejected").status_code == 409          # one decision per version
    assert decide(client, report, 99, "approved").status_code == 404
    bad = client.post(f"/reports/{report}/decision", headers=REVIEWER, json={"version_no": v, "decision": "approved",
                                                                            "comment": ""})
    assert bad.status_code == 422                                             # comment required


def test_read_only_fields_and_unknown_evidence(client, report):
    assert client.patch(f"/reports/{report}", json={"scores": {}}, headers=ANALYST).status_code == 422
    content = client.get(f"/reports/{report}", headers=ANALYST).json()["content"]
    diags = content["diagnostics"]
    diags[0]["evidence"][0]["response_id"] = "not-a-response"
    r = client.patch(f"/reports/{report}", json={"diagnostics": diags}, headers=ANALYST)
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNKNOWN_EVIDENCE"


def test_tampering_after_approval_blocks_export(client, report):
    v = submit(client, report)
    decide(client, report, v, "approved")
    with connect(client.app.state.settings) as db:
        row = db.one("SELECT version_id, content_json FROM report_versions WHERE report_id = ? AND version_no = ?",
                     (report, v))
        content = json.loads(row["content_json"]); content["notes"] = "sneaky"
        db.execute("UPDATE report_versions SET content_json = ? WHERE version_id = ?",
                   (json.dumps(content), row["version_id"]))
        db.commit()
    r = client.get(f"/reports/{report}/export", headers=ANALYST)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INTEGRITY_ERROR"
