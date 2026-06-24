"""Rollback API — PR / ticket / full project."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.base import AgentRunContext
from agents.rollback_agent import RollbackAgent
from database import get_db
from models import Project, WorkItem
from services.rollback_service import rollback_service

router = APIRouter(prefix="/api/rollback", tags=["rollback"])


class PRRollback(BaseModel):
    work_item_id: str
    reason: str
    actor: str = "user"


class ProjectRollback(BaseModel):
    project_id: str
    reason: str
    actor: str = "user"
    confirmation: str  # must equal "ROLLBACK PROJECT {name}"


@router.post("/pr")
async def rollback_pr(payload: PRRollback, db: Session = Depends(get_db)):
    return await rollback_service.rollback_pr(db, payload.work_item_id, payload.reason, payload.actor)


@router.post("/ticket")
async def rollback_ticket(payload: PRRollback, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, payload.work_item_id)
    if not wi:
        return {"error": "not found"}
    agent = RollbackAgent()
    ctx = AgentRunContext(db, session_id="rollback", project_id=wi.project_id, work_item=wi, mode="execution")
    return await agent.run(ctx, "ticket", payload.reason, payload.actor)


@router.post("/project")
async def rollback_project(payload: ProjectRollback, db: Session = Depends(get_db)):
    project = db.get(Project, payload.project_id)
    if not project:
        return {"error": "project not found"}
    expected = f"ROLLBACK PROJECT {project.name}"
    if payload.confirmation.strip() != expected:
        return {"error": "confirmation mismatch", "expected": expected}
    return await rollback_service.rollback_project(db, payload.project_id, payload.reason, payload.actor)
