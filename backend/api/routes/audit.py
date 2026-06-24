"""Audit log read API."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from services.audit_service import audit_service

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit(
    ticket_key: str | None = None,
    event_type: str | None = None,
    limit: int = 200,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    events = audit_service.list(db, ticket_key=ticket_key, event_type=event_type, limit=limit, offset=offset)
    return {
        "events": [
            {
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "ticket_key": e.ticket_key,
                "description": e.description,
                "llm_provider": e.llm_provider,
                "llm_model": e.llm_model,
                "langfuse_trace_id": e.langfuse_trace_id,
                "duration_ms": e.duration_ms,
                "run_number": e.run_number,
                "metadata": e.event_metadata,
            }
            for e in events
        ],
        "count": len(events),
    }
