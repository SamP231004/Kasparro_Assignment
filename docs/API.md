# 📡 API

All endpoints live under `/api`. The interactive reference is at **[/docs.html](https://kasparro-assignment-theta.vercel.app/docs.html)**,
generated from the live OpenAPI schema; Swagger UI is at `/api/docs`.

← [Back to README](../README.md)

---

## 🔐 Authentication

| Step | Request |
|---|---|
| Sign in | `POST /api/auth/login` `{"username": "analyst", "password": "…"}` → `{"token", "actor", "role"}` |
| Call the API | `Authorization: Bearer <token>` |
| Who am I | `GET /api/me` |

The server maps tokens to identities. A `role` or `actor` field sent by the caller is rejected (422), never trusted.

| Role | Allowed | Refused (403 `FORBIDDEN_ROLE`) |
|---|---|---|
| 🧑‍💻 `analyst` | import, analyse, create/edit reports, submit, export | approve / reject |
| 🧑‍⚖️ `reviewer` | approve / reject (comment required), export | import, analyse, edit, submit |

---

## 🗺️ Endpoints

| Method | Path | Role | Purpose |
|---|---|---|---|
| `GET` | `/health` | public | DB status, default mode, replay records, versions |
| `POST` | `/auth/login` | public | Credentials → bearer token |
| `GET` | `/auth/demo` | public | Demo accounts (only when `DEMO_LOGIN=true`) |
| `GET` | `/me` | any | Current identity |
| `POST` | `/datasets` | analyst | Import and validate (`{"source":"pack"}` or uploaded records) |
| `GET` | `/datasets` · `/datasets/{id}` | any | List / detail with rejected records |
| `POST` | `/analyses` | analyst | Start an analysis (`dataset_id`, `mode`, optional `response_ids`, `idempotency_key`) |
| `POST` | `/analyses/{id}/continue` | analyst | Process the next time-budgeted batch |
| `GET` | `/analyses` · `/analyses/{id}` | any | Status, counts, scores; `?include=results` for per-response labels |
| `GET` | `/analyses/{id}/responses/{rid}` | any | Answer, labels, evidence offsets, citations, model calls |
| `POST` | `/reports` | analyst | Create v1 draft from an analysis |
| `GET` | `/reports` · `/reports/{id}` | any | Versions, decisions, content (`?version_no=N`) |
| `PATCH` | `/reports/{id}` | analyst | Edit draft in place, or fork a new draft from a reviewed version |
| `POST` | `/reports/{id}/submit` | analyst | Freeze + hash |
| `POST` | `/reports/{id}/decision` | reviewer | `{version_no, decision, comment}` |
| `GET` | `/reports/{id}/export` | any | Approved and unchanged only; `?version_no=N` for an older approved version |
| `GET` | `/audit` | any | Every action and refusal |

---

## ⚠️ Errors

Every error has the same shape: `{"error": {"code", "message", "details"}}`.

| Status | Codes |
|---|---|
| 401 | `UNAUTHENTICATED`, `INVALID_CREDENTIALS` |
| 403 | `FORBIDDEN_ROLE`, `SELF_REVIEW` |
| 404 | `DATASET_NOT_FOUND`, `ANALYSIS_NOT_FOUND`, `REPORT_NOT_FOUND`, … |
| 409 | `INVALID_STATE`, `EXPORT_NOT_APPROVED`, `EXPORT_REJECTED`, `EXPORT_STALE`, `INTEGRITY_ERROR`, `MODE_NOT_CONFIGURED`, `ANALYSIS_NOT_FINISHED` |
| 413 | `PAYLOAD_TOO_LARGE`, `TOO_MANY_RECORDS` |
| 422 | `INVALID_REQUEST`, `NO_VALID_RECORDS`, `UNKNOWN_EVIDENCE`, `READ_ONLY_FIELDS`, `INCOMPLETE_REPORT` |

---

## 🔁 Example flow (analyse → edit → submit → reject / approve → export)

```bash
B=https://kasparro-assignment-theta.vercel.app/api
A=$(curl -s -X POST $B/auth/login -H 'content-type: application/json' -d '{"username":"analyst","password":"…"}' | jq -r .token)
R=$(curl -s -X POST $B/auth/login -H 'content-type: application/json' -d '{"username":"reviewer","password":"…"}' | jq -r .token)

curl -X POST $B/datasets  -H "Authorization: Bearer $A" -H 'content-type: application/json' -d '{"source":"pack"}'   # 201, or 200 reused
curl -X POST $B/analyses  -H "Authorization: Bearer $A" -H 'content-type: application/json' -d '{"dataset_id":"ds_…","mode":"replay"}'
curl -X POST $B/reports   -H "Authorization: Bearer $A" -H 'content-type: application/json' -d '{"analysis_id":"an_…"}'
curl -X POST $B/reports/rp_…/submit   -H "Authorization: Bearer $A"
curl -X POST $B/reports/rp_…/decision -H "Authorization: Bearer $A" -H 'content-type: application/json' \
     -d '{"version_no":1,"decision":"approved","comment":"x"}'                                   # 403 FORBIDDEN_ROLE
curl -X POST $B/reports/rp_…/decision -H "Authorization: Bearer $R" -H 'content-type: application/json' \
     -d '{"version_no":1,"decision":"rejected","comment":"D2 needs inspected sources"}'
curl $B/reports/rp_…/export -H "Authorization: Bearer $A"                                       # 409 EXPORT_REJECTED
curl -X PATCH $B/reports/rp_… -H "Authorization: Bearer $A" -H 'content-type: application/json' -d '{"notes":"fixed"}'  # v2 draft
curl -X POST $B/reports/rp_…/submit -H "Authorization: Bearer $A"
curl -X POST $B/reports/rp_…/decision -H "Authorization: Bearer $R" -H 'content-type: application/json' \
     -d '{"version_no":2,"decision":"approved","comment":"Evidence checked"}'
curl $B/reports/rp_…/export -H "Authorization: Bearer $A"                                       # 200 (v2)
curl -X PATCH $B/reports/rp_… -H "Authorization: Bearer $A" -H 'content-type: application/json' -d '{"notes":"late"}'   # v3 draft
curl $B/reports/rp_…/export -H "Authorization: Bearer $A"                                       # 409 EXPORT_STALE
curl "$B/reports/rp_…/export?version_no=2" -H "Authorization: Bearer $A"                        # 200, superseded: true
```

The same sequence runs automatically with `python scripts/demo_flow.py [base-url]`, which prints PASS/FAIL per step.
