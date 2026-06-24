"""MODE 2 — work-item submission + clarification/split/correction flows."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.orchestrator import get_orchestrator
from api.deps import run_in_background
from database import get_db
from models import WorkItem, WorkItemStatus, WorkItemType
from services.knowledge_service import knowledge_service

router = APIRouter(prefix="/api/submit", tags=["submit"])


class WorkItemSubmission(BaseModel):
    type: str = "feature"
    title: str
    description: str = ""
    reproduction_steps: str = ""
    priority: str | None = None
    submitted_by: str = "user"
    project_id: str | None = None
    extra: dict = {}


class ClarificationAnswer(BaseModel):
    work_item_id: str
    answers: dict


class OverrideRequest(BaseModel):
    work_item_id: str
    reason: str = ""


def _create_work_item(db: Session, sub: WorkItemSubmission) -> WorkItem:
    project = (
        db.get(__import__("models").Project, sub.project_id)
        if sub.project_id
        else knowledge_service.get_default_project(db)
    ) or knowledge_service.get_default_project(db)
    raw = {
        "title": sub.title,
        "description": sub.description,
        "reproduction_steps": sub.reproduction_steps,
        "priority": sub.priority,
        "type": sub.type,
        **sub.extra,
    }
    wi = WorkItem(
        project_id=project.id,
        type=sub.type if sub.type in {t.value for t in WorkItemType} else "feature",
        source_mode=2,
        title=sub.title,
        raw_input_json=raw,
        status=WorkItemStatus.DRAFT.value,
        created_by=sub.submitted_by,
    )
    db.add(wi)
    db.commit()
    db.refresh(wi)
    return wi


@router.post("")
async def submit(sub: WorkItemSubmission, db: Session = Depends(get_db)):
    wi = _create_work_item(db, sub)
    orch = get_orchestrator()
    wid = wi.id
    run_in_background(lambda bg: orch.run_mode2(bg, bg.get(WorkItem, wid)))
    return {"work_item_id": wi.id, "status": "submitted", "title": wi.title}


@router.post("/clarify")
async def clarify(payload: ClarificationAnswer, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, payload.work_item_id)
    if not wi:
        return {"error": "work item not found"}
    raw = dict(wi.raw_input_json or {})
    raw["_clarification_rounds"] = int(raw.get("_clarification_rounds", 0)) + 1
    wi.raw_input_json = raw
    db.commit()
    orch = get_orchestrator()
    wid = wi.id
    run_in_background(lambda bg: orch.run_mode2(bg, bg.get(WorkItem, wid), clarification_answers=payload.answers))
    return {"work_item_id": wi.id, "status": "reprocessing", "round": raw["_clarification_rounds"]}


@router.post("/split")
async def split(work_item_id: str, sub_items: list[WorkItemSubmission], db: Session = Depends(get_db)):
    parent = db.get(WorkItem, work_item_id)
    if parent:
        parent.status = WorkItemStatus.CANCELLED.value
        db.commit()
    orch = get_orchestrator()
    created = []
    for sub in sub_items:
        if not sub.project_id and parent:
            sub.project_id = parent.project_id
        child = _create_work_item(db, sub)
        created.append(child.id)
        cid = child.id
        run_in_background(lambda bg, cid=cid: orch.run_mode2(bg, bg.get(WorkItem, cid)))
    return {"parent": work_item_id, "children": created}


@router.post("/duplicate/override")
async def override_duplicate(payload: OverrideRequest, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, payload.work_item_id)
    if not wi:
        return {"error": "not found"}
    from models import AuditEventType, DuplicateCheck
    from services.audit_service import audit_service
    from sqlalchemy import select

    dc = db.scalar(select(DuplicateCheck).where(DuplicateCheck.work_item_id == wi.id).order_by(DuplicateCheck.created_at.desc()))
    if dc:
        dc.override_reason = payload.reason
        dc.action_taken = "overridden"
        db.commit()
    audit_service.record(db, event_type=AuditEventType.DUPLICATE_OVERRIDDEN, actor_type="human", actor_id="user", ticket_key=wi.jira_key, project_id=wi.project_id, description="Duplicate override", output_snapshot={"reason": payload.reason})
    orch = get_orchestrator()
    wid = wi.id
    raw = dict(wi.raw_input_json or {})
    raw["_duplicate_overridden"] = True
    wi.raw_input_json = raw
    db.commit()
    run_in_background(lambda bg: orch.run_mode2(bg, bg.get(WorkItem, wid)))
    return {"work_item_id": wi.id, "status": "reprocessing"}
