"""Human-in-the-loop review queue + gate decisions."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.orchestrator import get_orchestrator
from api.deps import run_in_background
from database import get_db
from models import (
    AuditEventType,
    GateStatus,
    HumanGate,
    RiskLevel,
    WorkItem,
)
from services.audit_service import audit_service
from services.github_service import get_github_service

router = APIRouter(prefix="/api/review", tags=["review"])


class GateDecision(BaseModel):
    gate_id: str
    approved: bool
    reviewer_id: str = "reviewer"
    feedback: str = ""


def _expire_stale(db: Session) -> None:
    """Expire Medium gates past their deadline → escalate to High."""
    now = datetime.now(timezone.utc)
    stale = db.scalars(
        select(HumanGate).where(HumanGate.status == GateStatus.PENDING.value, HumanGate.expires_at.isnot(None))
    ).all()
    for g in stale:
        exp = g.expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp and exp < now:
            g.status = GateStatus.EXPIRED.value
            wi = db.get(WorkItem, g.work_item_id)
            if wi and wi.risk_level == RiskLevel.MEDIUM.value:
                wi.risk_level = RiskLevel.HIGH.value
            audit_service.record(db, event_type=AuditEventType.HUMAN_GATE_EXPIRED, actor_type="system", actor_id="scheduler", ticket_key=wi.jira_key if wi else None, description="Medium gate expired → escalated to High")
    db.commit()


def _serialize_gate(db: Session, g: HumanGate) -> dict:
    wi = db.get(WorkItem, g.work_item_id)
    expires = g.expires_at
    countdown = None
    if expires:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        countdown = int((expires - datetime.now(timezone.utc)).total_seconds())
    return {
        "gate_id": g.id,
        "gate_type": g.gate_type,
        "risk_level": g.risk_level,
        "status": g.status,
        "ticket_key": wi.jira_key if wi else None,
        "work_item_id": g.work_item_id,
        "title": wi.title if wi else "",
        "type": wi.type if wi else "",
        "submitter": wi.created_by if wi else "",
        "created_at": g.created_at.isoformat() if g.created_at else None,
        "expires_at": expires.isoformat() if expires else None,
        "countdown_seconds": countdown,
        "content": g.content_json,
    }


@router.get("/queue")
async def queue(db: Session = Depends(get_db)):
    _expire_stale(db)
    gates = db.scalars(
        select(HumanGate).where(HumanGate.status.in_([GateStatus.PENDING.value, GateStatus.EXPIRED.value])).order_by(HumanGate.created_at.asc())
    ).all()
    serial = [_serialize_gate(db, g) for g in gates]
    return {
        "plan": [g for g in serial if g["gate_type"] == "plan" and g["status"] == "pending"],
        "code": [g for g in serial if g["gate_type"] == "code" and g["status"] == "pending"],
        "pr": [g for g in serial if g["gate_type"] == "pr" and g["status"] == "pending"],
        "escalated": [g for g in serial if g["status"] == "expired" or g["risk_level"] == "critical"],
        "count": len([g for g in serial if g["status"] == "pending"]),
    }


@router.get("/diff/{work_item_id}")
async def diff(work_item_id: str, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, work_item_id)
    if not wi:
        return {"error": "not found"}
    from models import ExecutionRun

    run = db.scalar(
        select(ExecutionRun).where(ExecutionRun.work_item_id == wi.id, ExecutionRun.agent_name == "BuilderAgent").order_by(ExecutionRun.started_at.desc())
    )
    branch = (run.output_json or {}).get("branch") if run else None
    diff_text = get_github_service().get_diff(branch) if branch else "(no branch yet)"
    return {"branch": branch, "diff": diff_text}


@router.post("/decide")
async def decide(decision: GateDecision, db: Session = Depends(get_db)):
    orch = get_orchestrator()
    gid = decision.gate_id
    approved = decision.approved
    reviewer = decision.reviewer_id
    feedback = decision.feedback
    if not approved and not feedback.strip():
        return {"error": "feedback is required when requesting changes / rejecting"}
    run_in_background(lambda bg: orch.resume_after_gate(bg, gid, approved, reviewer, feedback))
    return {"gate_id": gid, "decision": "approved" if approved else "changes_requested", "status": "processing"}
