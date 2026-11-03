"""FastAPI application. Mounted under /api by api/index.py (Vercel entry and local server)."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import CATEGORY_VERSION, PROMPT_TEMPLATE_VERSION, RULES_VERSION, SCORING_VERSION
from .auth import Identity, login, require, resolve
from .config import Settings, load_settings
from .db import DB, check_db, connect, init_db
from .errors import ApiError
from .ingest import get_dataset, import_records, load_pack
from .pipeline import get_analysis, response_detail, run_batch, start_analysis
from .review import create_report, decide, export_report, get_report, patch_report, submit_report

MAX_BODY_BYTES = 8 * 1024 * 1024


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a caller-supplied "role" or "actor" is rejected, never trusted


class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class DatasetImport(Strict):
    source: Literal["pack", "upload"] = "upload"
    prompts: list[dict[str, Any]] | None = None
    responses: list[dict[str, Any]] | None = None
    citations: list[dict[str, Any]] | None = None
    payloads: list[dict[str, Any]] | None = None


class AnalysisCreate(Strict):
    dataset_id: str = Field(min_length=1, max_length=64)
    mode: Literal["stub", "replay", "local", "live"] | None = None
    response_ids: list[str] | None = Field(default=None, max_length=5000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=100)
    record_replay: bool = False


class ReportCreate(Strict):
    analysis_id: str = Field(min_length=1, max_length=64)


class EvidenceRef(Strict):
    response_id: str
    prompt_id: str | None = None
    engine: str | None = None
    claims: dict[str, Any] = Field(default_factory=dict)
    excerpt: str = Field(min_length=1, max_length=2000)
    char_start: int | None = None
    char_end: int | None = None
    source_field: Literal["answer_text"] = "answer_text"


class Diagnostic(Strict):
    id: str = Field(max_length=10)
    key: str | None = None
    kind: Literal["win", "loss"]
    affected: int | None = None
    title: str = Field(min_length=1, max_length=300)
    pattern: str = Field(min_length=1, max_length=4000)
    hypothesis: str = Field(min_length=1, max_length=4000)
    test: str = Field(min_length=1, max_length=4000)
    evidence: list[EvidenceRef] = Field(min_length=1, max_length=20)


class Remedy(Strict):
    id: str = Field(max_length=10)
    priority: int = Field(ge=1, le=10)
    diagnostic_ids: list[str] = Field(min_length=1)
    problem: str = Field(min_length=1, max_length=1000)
    supporting_evidence: list[str] = Field(default_factory=list)
    title: str = Field(min_length=1, max_length=300)
    action: str = Field(min_length=1, max_length=4000)
    expected_benefit: str = Field(min_length=1, max_length=2000)
    effort: str = Field(min_length=1, max_length=200)
    uncertainty: str = Field(min_length=1, max_length=1000)
    validation: str = Field(min_length=1, max_length=2000)


class ReportPatch(Strict):
    title: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    notes: str | None = Field(default=None, max_length=20000)
    diagnostics: list[Diagnostic] | None = Field(default=None, max_length=10)
    remedies: list[Remedy] | None = Field(default=None, max_length=10)


class DecisionIn(Strict):
    version_no: int = Field(ge=1)
    decision: Literal["approved", "rejected"]
    comment: str = Field(min_length=1, max_length=4000)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    init_db(settings)
    app = FastAPI(title="Kasparro AI-visibility analysis API", version="1.0.0",
                  description="Import → analyse → report → submit → review → export. "
                              "Authenticate with `Authorization: Bearer <ANALYST_TOKEN|REVIEWER_TOKEN>`.")
    app.state.settings = settings

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return JSONResponse(exc.body(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        errs = [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()[:20]]
        return JSONResponse({"error": {"code": "INVALID_REQUEST", "message": "Request failed validation",
                                       "details": {"errors": errs}}}, status_code=422)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        return JSONResponse({"error": {"code": "INTERNAL_ERROR", "message": type(exc).__name__, "details": {}}},
                            status_code=500)

    @app.middleware("http")
    async def _limit_body(request: Request, call_next):
        size = request.headers.get("content-length")
        if size and size.isdigit() and int(size) > MAX_BODY_BYTES:
            return JSONResponse({"error": {"code": "PAYLOAD_TOO_LARGE", "message": f"Body exceeds {MAX_BODY_BYTES} bytes",
                                           "details": {}}}, status_code=413)
        return await call_next(request)

    def get_db():
        with connect(settings) as db:
            yield db

    def identity(authorization: str | None = Header(default=None)) -> Identity:
        return resolve(authorization, settings.identities)

    @app.get("/health", tags=["system"], summary='Service health', description='Database status, default model mode, recorded replay outputs and rule/prompt/scoring versions. No authentication.', openapi_extra={"x-roles": []})
    def health():
        from .llm.replay import ReplayAdapter

        replay_n = len(ReplayAdapter(settings.replay_dir, PROMPT_TEMPLATE_VERSION).records)
        return {"status": "ok", "db": check_db(settings), "db_kind": "postgres" if settings.database_url else "sqlite",
                "default_mode": settings.llm_mode,
                "modes": {"stub": True, "replay": replay_n > 0, "local": settings.ollama_base_url,
                          "live": settings.anthropic_api_key_present},
                "replay_records": replay_n, "identities_configured": len(settings.identities),
                "versions": {"rules": RULES_VERSION, "prompt_template": PROMPT_TEMPLATE_VERSION,
                             "scoring": SCORING_VERSION, "categories": CATEGORY_VERSION}}

    @app.post("/auth/login", tags=["auth"], summary='Sign in with username and password', description="Exchanges credentials configured on the server for that identity's bearer token. The caller cannot choose a role.", openapi_extra={"x-roles": []})
    def auth_login(body: LoginIn, db: DB = Depends(get_db)):
        try:
            token, who = login(body.username, body.password, settings.accounts, settings.identities)
        except ApiError:
            db.audit(body.username[:100], None, "auth.login", None, "denied:INVALID_CREDENTIALS")
            db.commit()
            raise
        db.audit(who.actor, who.role, "auth.login", None, "ok")
        db.commit()
        return {"token": token, "actor": who.actor, "role": who.role}

    @app.get("/auth/demo", tags=["auth"], summary='Demo accounts', description='Lists demo credentials for the login page, only when DEMO_LOGIN=true; otherwise returns enabled=false.', openapi_extra={"x-roles": []})
    def auth_demo():
        """Demo credentials for the login page, only when DEMO_LOGIN=true. Roles still come from the server."""
        if not settings.demo_login:
            return {"enabled": False, "accounts": []}
        by_token = {tok: (user, pw) for user, (pw, tok) in settings.accounts.items()}
        out = []
        for tok, (actor, role) in settings.identities.items():
            if tok in by_token:
                out.append({"role": role, "actor": actor, "username": by_token[tok][0], "password": by_token[tok][1]})
        return {"enabled": True, "accounts": sorted(out, key=lambda a: a["role"])}

    @app.get("/me", tags=["system"], summary='Current identity', description='The actor and role the server derives from your token.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def me(who: Identity = Depends(identity)):
        return {"actor": who.actor, "role": who.role}

    # ---------------- datasets
    @app.post("/datasets", tags=["datasets"], status_code=201, summary='Import and validate a dataset', description='Imports prompts, responses and citations, either uploaded or from the server-side pack. Invalid records are rejected with reasons while valid ones are kept. Identical content returns the existing dataset (200, reused=true); a response ID with different content is rejected as DUPLICATE_ID_CONFLICT.', openapi_extra={"x-roles": ['analyst']})
    def import_dataset(body: DatasetImport, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        if body.source == "pack":
            if body.prompts or body.responses or body.citations:
                raise ApiError(422, "INVALID_INPUT", "Use either source='pack' or uploaded records, not both")
            payload = load_pack(settings.pack_dir)
        else:
            payload = body.model_dump()
        result, status = import_records(db, settings, payload, who.actor, body.source)
        return JSONResponse(result, status_code=status)

    @app.get("/datasets", tags=["datasets"], summary='List datasets', description='Imported datasets, newest first.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def list_datasets(who: Identity = Depends(identity), db: DB = Depends(get_db)):
        return db.all("SELECT dataset_id, run_id, source, imported_by, imported_at FROM datasets ORDER BY imported_at DESC")

    @app.get("/datasets/{dataset_id}", tags=["datasets"], summary='Get a dataset', description='Counts and the list of rejected records with reasons.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def read_dataset(dataset_id: str, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        ds = get_dataset(db, dataset_id)
        if not ds:
            raise ApiError(404, "DATASET_NOT_FOUND", f"dataset '{dataset_id}' does not exist")
        return ds

    # ---------------- analyses
    @app.post("/analyses", tags=["analyses"], status_code=201, summary='Start an analysis', description='Classifies every response (rules + model step + guards) in time-budgeted batches. Returns status `partial` with a `next` link when the budget runs out; call /continue until `completed`. A repeated idempotency_key returns the original analysis.', openapi_extra={"x-roles": ['analyst']})
    def create_analysis(body: AnalysisCreate, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        result, status = start_analysis(db, settings, who, body.dataset_id, body.mode, body.response_ids,
                                        body.idempotency_key, record_replay=body.record_replay)
        return JSONResponse(result, status_code=status)

    @app.post("/analyses/{analysis_id}/continue", tags=["analyses"], summary='Continue a partial analysis', description='Processes the next batch of pending responses.', openapi_extra={"x-roles": ['analyst']})
    def continue_analysis(analysis_id: str, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        return run_batch(db, settings, analysis_id)

    @app.get("/analyses", tags=["analyses"], summary='List analyses', description='All analysis runs with mode, model and status.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def list_analyses(who: Identity = Depends(identity), db: DB = Depends(get_db)):
        return db.all("SELECT analysis_id, dataset_id, status, llm_mode, model_id, started_by, started_at, finished_at "
                      "FROM analysis_runs ORDER BY started_at DESC")

    @app.get("/analyses/{analysis_id}", tags=["analyses"], summary='Get an analysis', description='Status, counts, failures, needs-review rows, versions and scores. Add include=results for per-response labels and evidence.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def read_analysis(analysis_id: str, include: str | None = Query(default=None, pattern="^results$"),
                      who: Identity = Depends(identity), db: DB = Depends(get_db)):
        return get_analysis(db, analysis_id, include_results=include == "results")

    @app.get("/analyses/{analysis_id}/responses/{response_id}", tags=["analyses"], summary='Inspect one response', description='Archived answer, labels, evidence spans with offsets, citations, rule signals, model calls and capture metadata.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def read_response_result(analysis_id: str, response_id: str, who: Identity = Depends(identity),
                             db: DB = Depends(get_db)):
        return response_detail(db, analysis_id, response_id)

    # ---------------- reports & review
    @app.post("/reports", tags=["reports"], status_code=201, summary='Create a report', description='Builds version 1 (draft) from a finished analysis: scores, three evidence-backed diagnostics and three prioritised remedies.', openapi_extra={"x-roles": ['analyst']})
    def new_report(body: ReportCreate, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        return create_report(db, who, body.analysis_id)

    @app.get("/reports", tags=["reports"], summary='List reports', description='Each report with its latest version and state.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def list_reports(who: Identity = Depends(identity), db: DB = Depends(get_db)):
        rows = db.all("SELECT r.report_id, r.analysis_id, r.created_by, r.created_at, v.version_no, v.state "
                      "FROM reports r JOIN report_versions v ON v.report_id = r.report_id ORDER BY r.created_at DESC, "
                      "v.version_no")
        latest: dict[str, dict] = {}
        for r in rows:
            latest[r["report_id"]] = r
        return list(latest.values())

    @app.get("/reports/{report_id}", tags=["reports"], summary='Get a report', description='All versions with states and decisions, and the content of the latest (or ?version_no=N) version.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def read_report(report_id: str, version_no: int | None = Query(default=None, ge=1),
                    who: Identity = Depends(identity), db: DB = Depends(get_db)):
        return get_report(db, report_id, version_no)

    @app.patch("/reports/{report_id}", tags=["reports"], summary='Edit a report', description='Edits a draft in place. If the latest version is submitted, approved or rejected, creates a new draft version that needs its own review; older versions never change.', openapi_extra={"x-roles": ['analyst']})
    def edit_report(report_id: str, body: ReportPatch, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        patch = body.model_dump(exclude_unset=True, mode="json")
        if not patch:
            raise ApiError(422, "EMPTY_PATCH", "Nothing to change")
        return patch_report(db, who, report_id, patch)

    @app.post("/reports/{report_id}/submit", tags=["reports"], summary='Submit for review', description='Freezes the latest draft and records its SHA-256 content hash.', openapi_extra={"x-roles": ['analyst']})
    def submit(report_id: str, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst")
        return submit_report(db, who, report_id)

    @app.post("/reports/{report_id}/decision", tags=["reports"], summary='Approve or reject', description='Records one decision with a required comment on a submitted version. The submitter cannot review their own version.', openapi_extra={"x-roles": ['reviewer']})
    def decision(report_id: str, body: DecisionIn, who: Identity = Depends(identity), db: DB = Depends(get_db)):
        if who.role != "reviewer":
            db.audit(who.actor, who.role, "report.decision", report_id, "denied:FORBIDDEN_ROLE")
            db.commit()
        require(who, "reviewer")
        return decide(db, who, report_id, body.version_no, body.decision, body.comment.strip())

    @app.get("/reports/{report_id}/export", tags=["reports"], summary='Export an approved version', description='Returns the latest version only if it is approved and unchanged since approval (409 EXPORT_NOT_APPROVED / EXPORT_REJECTED / EXPORT_STALE / INTEGRITY_ERROR otherwise). ?version_no=N exports that exact approved version, labelled superseded.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def export(report_id: str, version_no: int | None = Query(default=None, ge=1),
               who: Identity = Depends(identity), db: DB = Depends(get_db)):
        require(who, "analyst", "reviewer")
        return export_report(db, who, report_id, version_no)

    @app.get("/audit", tags=["system"], summary='Audit log', description='Every action and every refusal, newest first.', openapi_extra={"x-roles": ['analyst', 'reviewer']})
    def audit(limit: int = Query(default=100, ge=1, le=1000), who: Identity = Depends(identity),
              db: DB = Depends(get_db)):
        return db.all("SELECT at, actor, role, action, target, outcome, detail_json FROM audit_log "
                      "ORDER BY at DESC LIMIT ?", (limit,))

    return app
