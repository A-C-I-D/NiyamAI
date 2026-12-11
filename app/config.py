"""Central configuration and filesystem layout.

Paths are resolved lazily so tests can point NIYAMAI_DATA_DIR at a temp folder
before any database or document is opened.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Load .env once, without overriding real environment variables.
load_dotenv(PROJECT_ROOT / ".env", override=False)


def data_dir() -> Path:
    raw = os.environ.get("NIYAMAI_DATA_DIR")
    path = Path(raw).expanduser() if raw else PROJECT_ROOT / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def regulations_dir() -> Path:
    path = data_dir() / "regulations"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def plans_dir() -> Path:
    path = data_dir() / "plans"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "niyamai.db"


def seed_dir() -> Path:
    return PROJECT_ROOT / "data" / "regulations" / "seed"


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


DEFAULT_SETTINGS = {
    "llm_provider": "ollama",             # none | ollama | openai
    "llm_model": "qwen3.5:9b",            # local model available in Ollama
    "llm_base_url": "http://localhost:11434",
    "llm_api_key": "",
    "llm_timeout": "120",
    "explanation_mode": "template",       # template | ai
    "require_verified_docs": "false", # if true, demo/unverified evidence cannot satisfy a rule
    "allow_demo_data": "true",
    "engine_version": "1.0.0",
}


def llm_settings() -> dict:
    """Only explicitly-set NIYAMAI_LLM_* environment variables.

    Empty values mean "not set", so values saved in the desktop Settings page
    (SQLite) are used instead. Environment variables remain an override for
    headless or server deployments.
    """
    return {
        "provider": env("NIYAMAI_LLM_PROVIDER").lower(),
        "model": env("NIYAMAI_LLM_MODEL"),
        "base_url": env("NIYAMAI_LLM_BASE_URL"),
        "api_key": env("NIYAMAI_LLM_API_KEY"),
        "timeout": env("NIYAMAI_LLM_TIMEOUT"),
    }
