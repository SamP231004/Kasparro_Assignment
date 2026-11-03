"""Engineering tests use deterministic stubs (mode=stub/replay). They test mechanics, not model quality."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kvis.api import create_app  # noqa: E402
from kvis.config import Settings  # noqa: E402
from kvis.db import drop_all  # noqa: E402

ANALYST = {"Authorization": "Bearer test-analyst"}
REVIEWER = {"Authorization": "Bearer test-reviewer"}


def _load(rel: str) -> list[dict]:
    return [json.loads(l) for l in (ROOT / rel).read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.fixture(scope="session")
def pack() -> dict:
    return {"prompts": _load("data/prompts.jsonl"), "responses": _load("data/responses.jsonl"),
            "citations": _load("data/citations.jsonl")}


def rid(pack: dict, engine: str, n: int) -> str:
    pid = f"kasparro:ai_shortlisting:{n:03d}"
    return next(r["response_id"] for r in pack["responses"] if r["engine"] == engine and r["prompt_id"] == pid)


@pytest.fixture
def make_client(tmp_path, pack):
    def _make(scenarios: dict | None = None, **overrides) -> TestClient:
        scen = tmp_path / "scenarios.json"
        scen.write_text(json.dumps({"by_response_id": scenarios or {}}))
        s = Settings(sqlite_path=str(tmp_path / "test.db"), pack_dir=str(ROOT),
                     identities={"test-analyst": ("analyst-1", "analyst"), "test-reviewer": ("reviewer-1", "reviewer")},
                     accounts={"analyst": ("a-pass", "test-analyst"), "reviewer": ("r-pass", "test-reviewer")},
                     llm_mode="stub", stub_scenarios_path=str(scen), replay_dir=str(tmp_path / "replay"),
                     llm_timeout_s=1.0)
        for k, v in overrides.items():
            setattr(s, k, v)
        pg = os.environ.get("KVIS_TEST_DATABASE_URL")  # optional: run the same suite against Neon/Postgres
        if pg:
            s.database_url = pg
            drop_all(s)
        return TestClient(create_app(s))
    return _make


@pytest.fixture
def client(make_client):
    return make_client()


def import_pack(c: TestClient) -> str:
    r = c.post("/datasets", json={"source": "pack"}, headers=ANALYST)
    assert r.status_code in (200, 201), r.text
    return r.json()["dataset_id"]


def finished_analysis(c: TestClient, ds: str, **body) -> dict:
    r = c.post("/analyses", json={"dataset_id": ds, **body}, headers=ANALYST)
    assert r.status_code in (200, 201), r.text
    a = r.json()
    while a["status"] == "partial":
        a = c.post(f"/analyses/{a['analysis_id']}/continue", headers=ANALYST).json()
    return a
