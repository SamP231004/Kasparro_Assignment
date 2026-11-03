"""Model timeout, empty and malformed output, replay miss, unavailable mode: failures stay visible."""
import json
from pathlib import Path

import httpx
import pytest

from conftest import ANALYST, finished_analysis, import_pack
from kvis.llm.base import LlmError, LlmRequest
from kvis.llm.classifier import _parse
from kvis.llm.ollama import OllamaAdapter


FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "failure_injection.json").read_text(encoding="utf-8"))
SHORT = {"transient_timeout": "transient", "permanent_timeout": "permanent", "empty": "empty",
         "malformed": "malformed", "schema_violation": "schema"}


@pytest.fixture
def ids(pack):
    # branded responses from the controlled fixture (they need the model step); the rest are "not_selected"
    out = {SHORT[scenario]: response_id for response_id, scenario in FIXTURE["by_response_id"].items()}
    out["normal"] = FIXTURE["control_response_id"]
    assert set(out.values()) <= {r["response_id"] for r in pack["responses"]}
    return out


def test_failure_scenarios_are_bounded_and_visible(make_client, ids):
    c = make_client(FIXTURE["by_response_id"])
    ds = import_pack(c)
    a = finished_analysis(c, ds, response_ids=list(ids.values()))
    res = {r["response_id"]: r for r in c.get(f"/analyses/{a['analysis_id']}?include=results",
                                               headers=ANALYST).json()["results"]}
    assert a["status"] == "completed_with_failures"
    assert res[ids["transient"]]["status"] in ("ok", "needs_review")          # succeeded on attempt 3
    assert res[ids["permanent"]]["failure_code"] == "timeout"
    assert res[ids["empty"]]["failure_code"] == "empty_output"
    assert res[ids["malformed"]]["failure_code"] == "malformed_output"
    assert res[ids["schema"]]["failure_code"] == "malformed_output"
    for k in ("permanent", "empty", "malformed", "schema"):
        r = res[ids[k]]
        assert r["status"] == "failed" and r["mentioned"] is None and r["score"] is None  # nothing manufactured
    assert res[ids["normal"]]["status"] in ("ok", "needs_review")
    assert a["counts"]["skipped"] == 144 and a["counts"]["failed"] == 4
    # failed rows are excluded from the denominator, not scored as zero
    branded = a["scores"]["by_segment"]["branded"]
    assert branded["failed"] == 4 and branded["valid"] + branded["needs_review"] == 2
    assert {f["response_id"] for f in a["failures"] if f["status"] == "failed"} == \
        {ids["permanent"], ids["empty"], ids["malformed"], ids["schema"]}


def test_attempt_counts(make_client, ids):
    c = make_client({ids["transient"]: "transient_timeout", ids["permanent"]: "permanent_timeout",
                     ids["malformed"]: "malformed", ids["empty"]: "empty"})
    ds = import_pack(c)
    a = finished_analysis(c, ds, response_ids=[ids["transient"], ids["permanent"], ids["malformed"], ids["empty"]])
    from kvis.db import connect
    s = c.app.state.settings
    with connect(s) as db:
        n = {r["response_id"]: r["n"] for r in db.all(
            "SELECT response_id, COUNT(*) AS n FROM llm_calls WHERE analysis_id = ? GROUP BY response_id",
            (a["analysis_id"],))}
        modes = {r["mode"] for r in db.all("SELECT mode FROM llm_calls WHERE analysis_id = ?", (a["analysis_id"],))}
    assert n[ids["transient"]] == 3
    assert n[ids["permanent"]] == 3
    assert n[ids["malformed"]] == 2
    assert n[ids["empty"]] == 1
    assert modes == {"stub"}  # every trace labelled with its execution mode


def test_replay_miss_is_failure_not_guess(client, ids):
    ds = import_pack(client)
    a = finished_analysis(client, ds, mode="replay", response_ids=[ids["normal"], ids["empty"]])
    assert a["execution_mode"] == "replay"
    assert {f["failure_code"] for f in a["failures"] if f["status"] == "failed"} == {"replay_miss"}


def test_live_without_key_is_409(client):
    ds = import_pack(client)
    r = client.post("/analyses", json={"dataset_id": ds, "mode": "live"}, headers=ANALYST)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MODE_NOT_CONFIGURED"


def test_parse_rejects_garbage():
    assert _parse("", 1000)[1] == "empty_output"
    assert _parse("   ", 1000)[1] == "empty_output"
    assert _parse("{not json", 1000)[1] == "malformed_output"
    assert _parse('{"mentioned": true}', 1000)[1] == "malformed_output"
    assert _parse("x" * 2000, 1000)[1] == "malformed_output"


def test_ollama_timeout_maps_to_retryable_error(monkeypatch):
    def boom(*a, **k):
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(httpx, "post", boom)
    req = LlmRequest("r", 1, "sys", "user", "sha", {})
    with pytest.raises(LlmError) as exc:
        OllamaAdapter("http://localhost:1/v1", "m").complete(req, 0.1, 10)
    assert exc.value.code == "timeout" and exc.value.retryable


def test_partial_run_resumes(make_client):
    c = make_client(analysis_time_budget_s=0.0)
    ds = import_pack(c)
    r = c.post("/analyses", json={"dataset_id": ds}, headers=ANALYST).json()
    assert r["status"] == "partial" and r["counts"]["pending"] > 0
    rep = c.post("/reports", json={"analysis_id": r["analysis_id"]}, headers=ANALYST)
    assert rep.status_code == 409 and rep.json()["error"]["code"] == "ANALYSIS_NOT_FINISHED"
