"""Thin storage layer over SQLite (default) or Postgres/Neon (when DATABASE_URL is set).

SQL is written once with `?` placeholders; they are translated to `%s` for psycopg.
Every request opens its own connection, which suits serverless functions and Neon's pooler.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import PKG, Settings


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class DB:
    def __init__(self, conn: Any, kind: str):
        self.conn = conn
        self.kind = kind  # "sqlite" | "postgres"

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.kind == "postgres" else sql

    def execute(self, sql: str, params: tuple | list = ()) -> int:
        cur = self.conn.cursor()
        cur.execute(self._sql(sql), tuple(params))
        return cur.rowcount

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        if not rows:
            return
        cur = self.conn.cursor()
        cur.executemany(self._sql(sql), rows)

    def all(self, sql: str, params: tuple | list = ()) -> list[dict]:
        cur = self.conn.cursor()
        cur.execute(self._sql(sql), tuple(params))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def one(self, sql: str, params: tuple | list = ()) -> dict | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def close(self) -> None:
        self.conn.close()

    def audit(self, actor: str | None, role: str | None, action: str, target: str | None,
              outcome: str, detail: dict | None = None) -> None:
        self.execute(
            "INSERT INTO audit_log (audit_id, at, actor, role, action, target, outcome, detail_json) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (new_id("au"), now_iso(), actor, role, action, target, outcome,
             json.dumps(detail or {}, ensure_ascii=False)),
        )


def _connect(settings: Settings) -> DB:
    if settings.database_url:
        import psycopg  # imported lazily so SQLite-only installs work

        return DB(psycopg.connect(settings.database_url, connect_timeout=10), "postgres")
    # FastAPI may open the connection (dependency) and run the endpoint on different worker threads;
    # each connection still serves exactly one request, so cross-thread use is safe here.
    conn = sqlite3.connect(settings.sqlite_path, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return DB(conn, "sqlite")


@contextmanager
def connect(settings: Settings) -> Iterator[DB]:
    db = _connect(settings)
    try:
        yield db
    finally:
        db.close()


def init_db(settings: Settings) -> str:
    ddl = (PKG / "schema.sql").read_text(encoding="utf-8")
    ddl = "\n".join(line.split("--", 1)[0] for line in ddl.splitlines())  # schema has no "--" in literals
    with connect(settings) as db:
        for stmt in (s.strip() for s in ddl.split(";")):
            if stmt:
                db.execute(stmt)
        db.commit()
        return db.kind


TABLES = ("exports", "review_decisions", "report_versions", "reports", "llm_calls", "evidence_spans",
          "response_results", "analysis_runs", "provider_payloads", "citations", "dataset_responses", "responses",
          "prompts", "datasets", "audit_log")


def drop_all(settings: Settings) -> None:
    """Test helper: remove every table (children first). Never called by the app."""
    with connect(settings) as db:
        for t in TABLES:
            db.execute(f"DROP TABLE IF EXISTS {t}")
        db.commit()


def check_db(settings: Settings) -> str:
    try:
        with connect(settings) as db:
            db.one("SELECT 1 AS ok")
            return "ok"
    except Exception as exc:  # health endpoint must not crash
        return f"error: {type(exc).__name__}"
