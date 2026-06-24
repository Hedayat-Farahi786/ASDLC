"""Settings — LLM provider switching + integration health."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings as app_settings
from database import get_db
from models import AuditEventType
from services.audit_service import audit_service
from services.github_service import get_github_service
from services.jira_service import get_jira_service
from services.llm_service import get_llm_provider
from services.openhands_service import get_openhands_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ProviderSwitch(BaseModel):
    provider: str  # claude | gemini | ollama
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None


@router.get("")
async def get_settings():
    return {
        "llm_provider": app_settings.LLM_PROVIDER,
        "model": app_settings.active_model,
        "providers": ["claude", "gemini", "ollama"],
        "pipeline": {
            "auto_execute_low": app_settings.AUTO_EXECUTE_LOW_RISK,
            "auto_execute_medium": app_settings.AUTO_EXECUTE_MEDIUM_RISK,
            "auto_execute_high": app_settings.AUTO_EXECUTE_HIGH_RISK,
            "auto_execute_critical": app_settings.AUTO_EXECUTE_CRITICAL_RISK,
            "duplicate_block_threshold": app_settings.DUPLICATE_BLOCK_THRESHOLD,
            "duplicate_warn_threshold": app_settings.DUPLICATE_WARN_THRESHOLD,
            "min_test_coverage": app_settings.MIN_TEST_COVERAGE_PERCENT,
            "max_redo_attempts": app_settings.MAX_AGENT_REDO_ATTEMPTS,
            "human_gate_expiry_hours": app_settings.HUMAN_GATE_EXPIRY_HOURS,
        },
        "integrations": await health_payload(),
    }


async def health_payload() -> dict:
    llm = get_llm_provider()
    jira = get_jira_service()
    gh = get_github_service()
    oh = get_openhands_service()
    return {
        "llm": {"provider": llm.provider, "model": llm.model, "available": llm.available},
        "jira": await jira.health(),
        "github": gh.health(),
        "openhands": await oh.health(),
        "langfuse": {"enabled": app_settings.langfuse_enabled, "host": app_settings.LANGFUSE_HOST},
    }


@router.get("/health")
async def health():
    return await health_payload()


@router.post("/provider")
async def switch_provider(payload: ProviderSwitch, db: Session = Depends(get_db)):
    if payload.provider not in {"claude", "gemini", "ollama"}:
        return {"error": "invalid provider"}
    llm = get_llm_provider()
    old = llm.provider
    await llm.reload(payload.provider, payload.model and {"model": payload.model, "api_key": payload.api_key, "base_url": payload.base_url} or {"api_key": payload.api_key, "base_url": payload.base_url})
    audit_service.record(db, event_type=AuditEventType.LLM_PROVIDER_SWITCHED, actor_type="human", actor_id="user", description=f"LLM provider {old} → {payload.provider}", output_snapshot={"provider": payload.provider, "model": llm.model})
    return {"provider": llm.provider, "model": llm.model, "available": llm.available}
