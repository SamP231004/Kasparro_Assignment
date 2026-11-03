"""Invalid input and duplicate handling."""
import copy
from pathlib import Path

from conftest import ANALYST, finished_analysis, import_pack


def test_invalid_records_rejected_valid_survive(client, pack):
    prompts = pack["prompts"][:2]
    good = [r for r in pack["responses"] if r["prompt_id"] in {p["prompt_id"] for p in prompts}]
    bad_missing = copy.deepcopy(good[0]); bad_missing["response_id"] = "bad-1"; del bad_missing["answer_text"]
    bad_engine = copy.deepcopy(good[1]); bad_engine["response_id"] = "bad-2"; bad_engine["engine"] = "perplexity"
    bad_status = copy.deepcopy(good[2]); bad_status["response_id"] = "bad-3"; bad_status["capture_status"] = "failed"
    orphan_cit = {**pack["citations"][0], "citation_id": "CIT-X", "response_id": "does-not-exist"}
    body = {"prompts": prompts, "responses": good + [bad_missing, bad_engine, bad_status],
            "citations": [orphan_cit], "source": "upload"}
    r = client.post("/datasets", json=body, headers=ANALYST)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["counts"]["responses_new"] == len(good) == 6
    codes = {(x["id"], x["code"]) for x in d["rejected_records"]}
    assert ("bad-1", "SCHEMA_VIOLATION") in codes
    assert ("bad-2", "SCHEMA_VIOLATION") in codes
    assert ("bad-3", "SCHEMA_VIOLATION") in codes
    assert ("CIT-X", "ORPHAN_RECORD") in codes


def test_all_invalid_is_422(client, pack):
    r = client.post("/datasets", json={"prompts": [], "responses": [{"response_id": "x"}]}, headers=ANALYST)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "NO_VALID_RECORDS"


def test_wrong_shapes_are_422(client):
    assert client.post("/datasets", json={"responses": "nope"}, headers=ANALYST).status_code == 422
    assert client.post("/datasets", json={"responses": []}, headers=ANALYST).status_code == 422
    r = client.post("/datasets", json={"source": "pack", "role": "reviewer"}, headers=ANALYST)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"


def test_reimport_same_pack_is_reused_without_duplication(client):
    ds1 = import_pack(client)
    r = client.post("/datasets", json={"source": "pack"}, headers=ANALYST)
    assert r.status_code == 200 and r.json()["reused"] is True and r.json()["dataset_id"] == ds1
    assert client.get(f"/datasets/{ds1}", headers=ANALYST).json()["counts"]["responses_new"] == 150
    assert len(client.get("/datasets", headers=ANALYST).json()) == 1


def test_same_response_id_with_different_content_is_rejected(client, pack):
    import_pack(client)
    changed = copy.deepcopy(pack["responses"][0])
    changed["answer_text"] = "tampered"
    r = client.post("/datasets", json={"prompts": [], "responses": [changed, pack["responses"][1]]}, headers=ANALYST)
    assert r.status_code == 201
    d = r.json()
    assert any(x["code"] == "DUPLICATE_ID_CONFLICT" and x["id"] == changed["response_id"] for x in d["rejected_records"])
    assert d["counts"]["responses_reused"] == 1 and d["counts"]["responses_new"] == 0


def test_duplicate_inside_one_upload(client, pack):
    p = pack["prompts"][:1]
    r0 = next(r for r in pack["responses"] if r["prompt_id"] == p[0]["prompt_id"])
    r = client.post("/datasets", json={"prompts": p, "responses": [r0, r0]}, headers=ANALYST)
    assert r.status_code == 201
    assert any(x["code"] == "DUPLICATE_IN_UPLOAD" for x in r.json()["rejected_records"])
    assert r.json()["counts"]["responses_new"] == 1


def test_analysis_idempotency_key(client):
    ds = import_pack(client)
    a1 = finished_analysis(client, ds, idempotency_key="run-1")
    r = client.post("/analyses", json={"dataset_id": ds, "idempotency_key": "run-1"}, headers=ANALYST)
    assert r.status_code == 200 and r.json()["analysis_id"] == a1["analysis_id"]
    assert len(client.get("/analyses", headers=ANALYST).json()) == 1


def test_unknowns_stay_unknown_and_detail_is_traceable(client, pack):
    ds = import_pack(client)
    a = finished_analysis(client, ds)
    aimode = next(r for r in pack["responses"] if r["engine"] == "aimode")
    assert aimode["model_version"] is None and aimode["settings"]["force_web_search"] is None
    d = client.get(f"/analyses/{a['analysis_id']}/responses/{aimode['response_id']}", headers=ANALYST).json()
    assert d["response"]["model_version"] == "unknown"
    assert d["response"]["settings"]["force_web_search"] is None          # null preserved, not false
    assert all(c["publication_date"] is None for c in d["citations"])     # never invented
    assert d["citation_support"].startswith("unverified")
    payloads_supplied = (Path(__file__).resolve().parent.parent / "provenance" / "provider_payloads.jsonl").exists()
    assert d["provider_payload_archived"] is payloads_supplied  # provenance/ is optional in a pack copy
    assert d["result"]["status"] in ("ok", "needs_review")


def test_every_response_accounted_for(client):
    ds = import_pack(client)
    a = finished_analysis(client, ds)
    assert a["counts"]["eligible"] == 150 and a["counts"]["pending"] == 0
    assert sum(a["counts"][k] for k in ("ok", "needs_review", "failed", "skipped")) == 150
    assert a["execution_mode"] == "stub" and a["model_quality_verified"] is False
