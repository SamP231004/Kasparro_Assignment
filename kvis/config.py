"""Runtime configuration. Everything comes from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = Path(__file__).resolve().parent

VALID_MODES = ("stub", "replay", "local", "live")


def _load_dotenv() -> None:
    """Minimal .env loader (no dependency). Existing env vars win."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass
class Settings:
    database_url: str = ""
    sqlite_path: str = str(ROOT / "kvis.db")
    pack_dir: str = str(ROOT)
    # identities: token -> (actor, role). Derived from server config only.
    identities: dict[str, tuple[str, str]] = field(default_factory=dict)
    # username -> (password, token): password login exchanges credentials for that identity's token
    accounts: dict[str, tuple[str, str]] = field(default_factory=dict)
    demo_login: bool = False  # login page may display the demo credentials
    llm_mode: str = "stub"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5:7b-instruct"
    anthropic_model: str = "claude-opus-5-5"
    anthropic_api_key_present: bool = False
    live_budget_usd: float = 5.0
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2
    llm_max_output_tokens: int = 1500
    max_input_chars: int = 16000
    max_raw_output_chars: int = 8000
    max_calls_factor: int = 2
    analysis_time_budget_s: float = 45.0
    min_coverage: float = 0.8
    stub_scenarios_path: str = str(PKG / "config" / "stub_scenarios.json")
    replay_dir: str = str(ROOT / "replay")


def load_settings() -> Settings:
    _load_dotenv()
    s = Settings()
    s.database_url = os.environ.get("DATABASE_URL", "").strip()
    # Vercel's filesystem is read-only except /tmp: without Neon, fall back to an ephemeral SQLite file.
    default_sqlite = "/tmp/kvis.db" if os.environ.get("VERCEL") else s.sqlite_path
    s.sqlite_path = os.environ.get("APP_DB_PATH", default_sqlite)
    s.pack_dir = os.environ.get("PACK_DIR", s.pack_dir)
    ids: dict[str, tuple[str, str]] = {}
    accounts: dict[str, tuple[str, str]] = {}
    for role in ("analyst", "reviewer"):
        token = os.environ.get(f"{role.upper()}_TOKEN", "").strip()
        actor = os.environ.get(f"{role.upper()}_ACTOR", f"{role}-1").strip()
        if token:
            ids[token] = (actor, role)
            password = os.environ.get(f"{role.upper()}_PASSWORD", "").strip()
            username = os.environ.get(f"{role.upper()}_USERNAME", role).strip().lower()
            if password:
                accounts[username] = (password, token)
    s.identities = ids
    s.accounts = accounts
    s.demo_login = os.environ.get("DEMO_LOGIN", "").strip().lower() in ("1", "true", "yes")
    s.llm_mode = os.environ.get("LLM_MODE", s.llm_mode).strip().lower()
    s.ollama_base_url = os.environ.get("OLLAMA_BASE_URL", s.ollama_base_url)
    s.ollama_model = os.environ.get("OLLAMA_MODEL", s.ollama_model)
    s.anthropic_model = os.environ.get("ANTHROPIC_MODEL", s.anthropic_model)
    s.anthropic_api_key_present = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
    s.live_budget_usd = _float("LIVE_BUDGET_USD", s.live_budget_usd)
    s.llm_timeout_s = _float("LLM_TIMEOUT_S", s.llm_timeout_s)
    s.llm_max_retries = _int("LLM_MAX_RETRIES", s.llm_max_retries)
    s.llm_max_output_tokens = _int("LLM_MAX_OUTPUT_TOKENS", s.llm_max_output_tokens)
    s.analysis_time_budget_s = _float("ANALYSIS_TIME_BUDGET_S", s.analysis_time_budget_s)
    s.replay_dir = os.environ.get("REPLAY_DIR", s.replay_dir)
    s.stub_scenarios_path = os.environ.get("STUB_SCENARIOS_PATH", s.stub_scenarios_path)
    s.min_coverage = _float("MIN_COVERAGE", s.min_coverage)
    return s
