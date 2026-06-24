"""Immutable audit trail. Every meaningful action in the system lands here."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import AuditEvent, AuditEventType
from utils.logger import get_logger

log = get_logger("audit_service")


class AuditService:
    @staticmethod
    def record(
        db: Session,
        *,
        event_type: AuditEventType | str,
        actor_type: str,
        actor_id: str,
        description: str,
        ticket_key: str | None = None,
        project_id: str | None = None,
        input_snapshot: dict | None = None,
        output_snapshot: dict | None = None,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        llm_call_id: str | None = None,
        langfuse_trace_id: str | None = None,
        duration_ms: int | None = None,
        run_number: int | None = None,
        metadata: dict | None = None,
    ) -> AuditEvent:
        evt = AuditEvent(
            event_type=event_type.value if isinstance(event_type, AuditEventType) else event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            description=description,
            ticket_key=ticket_key,
            project_id=project_id,
            input_snapshot=_safe(input_snapshot),
            output_snapshot=_safe(output_snapshot),
            llm_provider=llm_provider,
            llm_model=llm_model,
            llm_call_id=llm_call_id,
            langfuse_trace_id=langfuse_trace_id,
            duration_ms=duration_ms,
            run_number=run_number,
            event_metadata=metadata or {},
        )
        db.add(evt)
        db.commit()
        db.refresh(evt)
        return evt

    @staticmethod
    def list(
        db: Session,
        *,
        ticket_key: str | None = None,
        event_type: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[AuditEvent]:
        stmt = select(AuditEvent).order_by(AuditEvent.timestamp.desc())
        if ticket_key:
            stmt = stmt.where(AuditEvent.ticket_key == ticket_key)
        if event_type:
            stmt = stmt.where(AuditEvent.event_type == event_type)
        stmt = stmt.limit(limit).offset(offset)
        return list(db.scalars(stmt))


def _safe(value: Any) -> dict:
    """Ensure JSON-serialisable; truncate giant blobs."""
    if value is None:
        return {}
    try:
        import json

        s = json.dumps(value, default=str)
        if len(s) > 20000:
            return {"_truncated": True, "preview": s[:20000]}
        return json.loads(s)
    except Exception:
        return {"_unserialisable": str(value)[:2000]}


audit_service = AuditService()
