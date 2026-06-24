"""Shared agent scaffolding: run records, audit, WebSocket eventing, LLM access.

Every agent extends :class:`BaseAgent`. The base owns the cross-cutting concerns
(ExecutionRun lifecycle, AgentEvent + AuditEvent logging, WebSocket streaming,
LangFuse-traced LLM access) so individual agents stay focused on their logic.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from models import (
    AgentEvent,
    AuditEventType,
    ExecutionRun,
    RunStatus,
    WorkItem,
)
from services.audit_service import audit_service
from services.llm_service import LLMProvider, get_llm_provider
from utils.logger import get_logger
from ws import broadcast


class AgentRunContext:
    """Carries per-pipeline state shared across agents in a single run."""

    def __init__(
        self,
        db: Session,
        *,
        session_id: str,
        project_id: str | None = None,
        work_item: WorkItem | None = None,
        mode: str = "ongoing",
        run_number: int = 1,
    ):
        self.db = db
        self.session_id = session_id
        self.project_id = project_id
        self.work_item = work_item
        self.mode = mode
        self.run_number = run_number
        self.scratch: dict[str, Any] = {}


class BaseAgent:
    name: str = "BaseAgent"
    phase: str = ""
    tool_used: str = ""
    mode: str = "ongoing"  # cosmetic: drives UI colour theme

    def __init__(self, llm: LLMProvider | None = None):
        self.llm = llm or get_llm_provider()
        self.log = get_logger(self.name)

    # --------------------------------------------------------------- eventing
    async def emit(
        self,
        ctx: AgentRunContext,
        action: str,
        *,
        status: str = "in_progress",
        detail: str = "",
        ticket: str | None = None,
        risk_level: str | None = None,
        extra: dict | None = None,
        event: str = "agent_action",
        requires_action: bool = False,
        action_url: str | None = None,
    ) -> None:
        payload = {
            "event": event,
            "mode": ctx.mode,
            "agent": self.name,
            "tool_used": self.tool_used,
            "action": action,
            "ticket": ticket or (ctx.work_item.jira_key if ctx.work_item else None),
            "status": status,
            "risk_level": risk_level or (ctx.work_item.risk_level if ctx.work_item else None),
            "run_number": ctx.run_number,
            "detail": detail,
            "llm_provider": self.llm.provider,
            "llm_model": self.llm.model,
            "requires_action": requires_action,
            "action_url": action_url,
            **(extra or {}),
        }
        await broadcast(payload)

    # --------------------------------------------------------------- run records
    def start_run(self, ctx: AgentRunContext, input_data: dict) -> ExecutionRun:
        run = ExecutionRun(
            work_item_id=ctx.work_item.id if ctx.work_item else None,
            run_number=ctx.run_number,
            agent_name=self.name,
            phase=self.phase,
            status=RunStatus.RUNNING.value,
            input_json=_jsonable(input_data),
            langfuse_session_id=ctx.session_id,
            llm_provider=self.llm.provider,
            llm_model=self.llm.model,
        )
        ctx.db.add(run)
        ctx.db.commit()
        ctx.db.refresh(run)
        audit_service.record(
            ctx.db,
            event_type=AuditEventType.AGENT_RUN_STARTED,
            actor_type="agent",
            actor_id=self.name,
            ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
            project_id=ctx.project_id,
            description=f"{self.name} started ({self.phase})",
            input_snapshot=_jsonable(input_data),
            run_number=ctx.run_number,
        )
        return run

    def finish_run(
        self,
        ctx: AgentRunContext,
        run: ExecutionRun,
        output: dict,
        *,
        status: RunStatus = RunStatus.COMPLETED,
    ) -> ExecutionRun:
        run.status = status.value
        run.output_json = _jsonable(output)
        run.completed_at = datetime.now(timezone.utc)
        meta = (output or {}).get("_llm_meta", {})
        run.llm_call_id = meta.get("llm_call_id")
        run.langfuse_trace_id = meta.get("langfuse_trace_id")
        ctx.db.commit()
        ctx.db.refresh(run)
        audit_service.record(
            ctx.db,
            event_type=AuditEventType.AGENT_RUN_COMPLETED
            if status == RunStatus.COMPLETED
            else AuditEventType.AGENT_RUN_FAILED,
            actor_type="agent",
            actor_id=self.name,
            ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
            project_id=ctx.project_id,
            description=f"{self.name} {status.value}",
            output_snapshot=_jsonable(output),
            llm_provider=run.llm_provider,
            llm_model=run.llm_model,
            llm_call_id=run.llm_call_id,
            langfuse_trace_id=run.langfuse_trace_id,
            run_number=ctx.run_number,
        )
        return run

    def add_event(self, ctx: AgentRunContext, run: ExecutionRun, event_type: str, message: str, detail: dict | None = None):
        ev = AgentEvent(
            execution_run_id=run.id,
            sequence=len(run.events) + 1 if run.events else 1,
            event_type=event_type,
            agent_name=self.name,
            message=message,
            detail=detail or {},
        )
        ctx.db.add(ev)
        ctx.db.commit()


def _jsonable(data: Any) -> dict:
    import json

    if data is None:
        return {}
    if not isinstance(data, dict):
        data = {"value": data}
    try:
        return json.loads(json.dumps(data, default=str))
    except Exception:
        return {"_unserialisable": str(data)[:2000]}
