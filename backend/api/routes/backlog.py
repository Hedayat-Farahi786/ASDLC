"""Backlog + dashboard summary endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from models import HumanGate, GateStatus, WorkItem, WorkItemStatus

router = APIRouter(prefix="/api/backlog", tags=["backlog"])


def _serialize(wi: WorkItem) -> dict:
    return {
        "id": wi.id,
        "jira_key": wi.jira_key,
        "jira_url": wi.jira_url,
        "title": wi.title,
        "type": wi.type,
        "status": wi.status,
        "risk_level": wi.risk_level,
        "story_points": wi.story_points,
        "source_mode": wi.source_mode,
        "created_by": wi.created_by,
        "created_at": wi.created_at.isoformat() if wi.created_at else None,
    }


@router.get("")
async def list_backlog(status: str | None = None, type: str | None = None, db: Session = Depends(get_db)):
    stmt = select(WorkItem).order_by(WorkItem.created_at.desc())
    if status:
        stmt = stmt.where(WorkItem.status == status)
    if type:
        stmt = stmt.where(WorkItem.type == type)
    items = db.scalars(stmt).all()
    return {"items": [_serialize(i) for i in items], "count": len(items)}


@router.get("/item/{work_item_id}")
async def get_item(work_item_id: str, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, work_item_id)
    if not wi:
        return {"error": "not found"}
    data = _serialize(wi)
    data.update({
        "raw_input": wi.raw_input_json,
        "enriched": wi.enriched_json,
        "validation_result": wi.validation_result_json,
    })
    return data


@router.get("/summary")
async def dashboard_summary(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(WorkItem)) or 0
    by_status = dict(db.execute(select(WorkItem.status, func.count()).group_by(WorkItem.status)).all())
    by_risk = dict(db.execute(select(WorkItem.risk_level, func.count()).group_by(WorkItem.risk_level)).all())
    by_type = dict(db.execute(select(WorkItem.type, func.count()).group_by(WorkItem.type)).all())
    pending_gates = db.scalar(
        select(func.count()).select_from(HumanGate).where(HumanGate.status == GateStatus.PENDING.value)
    ) or 0
    in_review = db.scalar(select(func.count()).select_from(WorkItem).where(WorkItem.status == WorkItemStatus.IN_REVIEW.value)) or 0
    return {
        "total_items": total,
        "by_status": by_status,
        "by_risk": by_risk,
        "by_type": by_type,
        "pending_gates": pending_gates,
        "in_review": in_review,
    }
