"""Central configuration for the ASDLC backend.

All runtime configuration is sourced from environment variables (loaded from a
`.env` file when present). Every setting has a sane default so the system can
boot and run in a degraded-but-functional mode even when external integrations
(Jira, GitHub, LangFuse, OpenHands) are not configured.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


class Settings:
    """Strongly-typed view over the process environment."""

    # ------------------------------------------------------------------ LLM
    LLM_PROVIDER: Literal["claude", "gemini", "ollama"] = os.getenv(
        "LLM_PROVIDER", "claude"
    )  # type: ignore[assignment]

    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen2.5-coder")

    # ------------------------------------------------------------- LangFuse
    LANGFUSE_PUBLIC_KEY: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    LANGFUSE_SECRET_KEY: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    LANGFUSE_HOST: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    # ----------------------------------------------------------------- Jira
    JIRA_BASE_URL: str = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    JIRA_EMAIL: str = os.getenv("JIRA_EMAIL", "")
    JIRA_API_TOKEN: str = os.getenv("JIRA_API_TOKEN", "")
    JIRA_PROJECT_KEY: str = os.getenv("JIRA_PROJECT_KEY", "PROJ")
    JIRA_STORY_POINTS_FIELD: str = os.getenv(
        "JIRA_STORY_POINTS_FIELD", "customfield_10016"
    )

    # --------------------------------------------------------------- GitHub
    GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "")
    GITHUB_REPO_OWNER: str = os.getenv("GITHUB_REPO_OWNER", "")
    GITHUB_REPO_NAME: str = os.getenv("GITHUB_REPO_NAME", "")

    # ------------------------------------------------------------ OpenHands
    OPENHANDS_BASE_URL: str = os.getenv("OPENHANDS_BASE_URL", "http://localhost:3000")
    OPENHANDS_API_KEY: str = os.getenv("OPENHANDS_API_KEY", "")

    # ------------------------------------------------------------- MetaGPT
    METAGPT_LLM_PROVIDER: str = os.getenv("METAGPT_LLM_PROVIDER", "openai_api")
    METAGPT_CONFIG_PATH: str = os.getenv(
        "METAGPT_CONFIG_PATH", "./metagpt_config/config2.yaml"
    )

    # --------------------------------------------------- Pipeline behaviour
    AUTO_EXECUTE_LOW_RISK: bool = _bool("AUTO_EXECUTE_LOW_RISK", True)
    AUTO_EXECUTE_MEDIUM_RISK: bool = _bool("AUTO_EXECUTE_MEDIUM_RISK", False)
    AUTO_EXECUTE_HIGH_RISK: bool = _bool("AUTO_EXECUTE_HIGH_RISK", False)
    AUTO_EXECUTE_CRITICAL_RISK: bool = _bool("AUTO_EXECUTE_CRITICAL_RISK", False)

    MAX_PARALLEL_EXECUTIONS: int = _int("MAX_PARALLEL_EXECUTIONS", 2)
    OPENHANDS_TIMEOUT_MINUTES: int = _int("OPENHANDS_TIMEOUT_MINUTES", 10)

    DUPLICATE_BLOCK_THRESHOLD: float = _float("DUPLICATE_BLOCK_THRESHOLD", 0.90)
    DUPLICATE_WARN_THRESHOLD: float = _float("DUPLICATE_WARN_THRESHOLD", 0.70)
    MIN_TEST_COVERAGE_PERCENT: int = _int("MIN_TEST_COVERAGE_PERCENT", 70)
    MAX_AGENT_REDO_ATTEMPTS: int = _int("MAX_AGENT_REDO_ATTEMPTS", 3)
    HUMAN_GATE_EXPIRY_HOURS: int = _int("HUMAN_GATE_EXPIRY_HOURS", 24)

    # ------------------------------------------------------------- Storage
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./asdlc.db")
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:3001")

    # ------------------------------------------------------------ Derived
    @property
    def active_model(self) -> str:
        return {
            "claude": self.ANTHROPIC_MODEL,
            "gemini": self.GEMINI_MODEL,
            "ollama": self.OLLAMA_MODEL,
        }.get(self.LLM_PROVIDER, self.ANTHROPIC_MODEL)

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.LANGFUSE_PUBLIC_KEY and self.LANGFUSE_SECRET_KEY)

    @property
    def jira_enabled(self) -> bool:
        return bool(self.JIRA_BASE_URL and self.JIRA_EMAIL and self.JIRA_API_TOKEN)

    @property
    def github_enabled(self) -> bool:
        return bool(self.GITHUB_TOKEN and self.GITHUB_REPO_OWNER and self.GITHUB_REPO_NAME)

    def auto_execute(self, risk_level: str) -> bool:
        return {
            "low": self.AUTO_EXECUTE_LOW_RISK,
            "medium": self.AUTO_EXECUTE_MEDIUM_RISK,
            "high": self.AUTO_EXECUTE_HIGH_RISK,
            "critical": self.AUTO_EXECUTE_CRITICAL_RISK,
        }.get((risk_level or "low").lower(), False)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
