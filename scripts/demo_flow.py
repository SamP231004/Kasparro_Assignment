"""End-to-end demo over HTTP: analyse > edit > submit > reject/approve > export, including denials.

    python scripts/demo_flow.py                       # against http://127.0.0.1:8000/api
    python scripts/demo_flow.py https://<app>.vercel.app/api

Tokens are read from ANALYST_TOKEN / REVIEWER_TOKEN (environment or .env).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kvis.config import load_settings  # noqa: E402  (loads .env)

import os  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/api").rstrip("/")
load_settings()
A = {"Authorization": f"Bearer {os.environ['ANALYST_TOKEN']}"}
R = {"Authorization": f"Bearer {os.environ['REVIEWER_TOKEN']}"}
http = httpx.Client(timeout=120)


def step(name: str, method: str, path: str, headers=None, expect: int | tuple = 200, **kw):
    r = http.request(method, BASE + path, headers=headers, **kw)
    ok = r.status_code in (expect if isinstance(expect, tuple) else (expect,))
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text
    brief = body.get("error") if isinstance(body, dict) and "error" in body else None
    print(f"{'PASS' if ok else 'FAIL'}  {r.status_code}  {name}" + (f"  -> {brief['code']}" if brief else ""))
    if not ok:
        print(json.dumps(body, indent=1)[:1500])
        raise SystemExit(1)
    return body


step("health", "GET", "/health")
ds = step("import pack (or reuse)", "POST", "/datasets", A, (200, 201), json={"source": "pack"})["dataset_id"]
step("re-import is reused, not duplicated", "POST", "/datasets", A, 200, json={"source": "pack"})
an = step("start analysis", "POST", "/analyses", A, (200, 201), json={"dataset_id": ds})
while an["status"] == "partial":
    an = step("continue analysis", "POST", f"/analyses/{an['analysis_id']}/continue", A)
print(f"      mode={an['execution_mode']} counts={an['counts']}")
rep = step("create report", "POST", "/reports", A, 201, json={"analysis_id": an["analysis_id"]})["report_id"]
step("reviewer cannot edit", "PATCH", f"/reports/{rep}", R, 403, json={"notes": "x"})
step("analyst edits draft", "PATCH", f"/reports/{rep}", A, json={"summary": "Draft summary for review."})
step("export draft refused", "GET", f"/reports/{rep}/export", A, 409)
step("submit v1", "POST", f"/reports/{rep}/submit", A)
step("analyst cannot approve (wrong role)", "POST", f"/reports/{rep}/decision", A, 403,
     json={"version_no": 1, "decision": "approved", "comment": "self-approval attempt"})
step("reviewer rejects v1", "POST", f"/reports/{rep}/decision", R,
     json={"version_no": 1, "decision": "rejected", "comment": "D2 evidence needs inspected sources"})
step("export of rejected version refused", "GET", f"/reports/{rep}/export", A, 409)
step("edit after rejection -> v2 draft", "PATCH", f"/reports/{rep}", A, json={"notes": "Sources marked unverified."})
step("submit v2", "POST", f"/reports/{rep}/submit", A)
step("reviewer approves v2", "POST", f"/reports/{rep}/decision", R,
     json={"version_no": 2, "decision": "approved", "comment": "Evidence checked against response IDs"})
step("export approved v2", "GET", f"/reports/{rep}/export", A)
step("edit after approval -> v3 draft", "PATCH", f"/reports/{rep}", A, json={"notes": "late change"})
step("export now stale (v3 unreviewed)", "GET", f"/reports/{rep}/export", A, 409)
old = step("export old approved v2 explicitly", "GET", f"/reports/{rep}/export?version_no=2", A)
print(f"      exported v{old['version_no']} superseded={old['superseded']} sha={old['content_sha256'][:12]}")
print("demo complete")
