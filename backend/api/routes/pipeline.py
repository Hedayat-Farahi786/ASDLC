"""Pipeline control — trigger execution, inspect live runs."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.orchestrator import get_orchestrator
from api.deps import run_in_background
from database import get_db
from models import ExecutionRun, WorkItem

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


@router.post("/execute/{work_item_id}")
async def execute(work_item_id: str, db: Session = Depends(get_db)):
    wi = db.get(WorkItem, work_item_id)
    if not wi:
        return {"error": "not found"}
    orch = get_orchestrator()
    run_in_background(lambda bg: orch.run_execution(bg, work_item_id))
    return {"started": True, "work_item_id": work_item_id, "risk_level": wi.risk_level}


@router.post("/redo/{work_item_id}")
async def redo(work_item_id: str, phase: str = "building", db: Session = Depends(get_db)):
    wi = db.get(WorkItem, work_item_id)
    if not wi:
        return {"error": "not found"}
    orch = get_orchestrator()
    run_in_background(lambda bg: orch.run_execution(bg, work_item_id, redo_phase=phase))
    return {"started": True, "work_item_id": work_item_id, "phase": phase}


@router.get("/runs/{work_item_id}")
async def runs(work_item_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(ExecutionRun).where(ExecutionRun.work_item_id == work_item_id).order_by(ExecutionRun.started_at.asc())
    ).all()
    return {
        "runs": [
            {
                "id": r.id,
                "agent": r.agent_name,
                "phase": r.phase,
                "run_number": r.run_number,
                "status": r.status,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "langfuse_trace_id": r.langfuse_trace_id,
            }
            for r in rows
        ]
    }


@router.get("/active")
async def active(db: Session = Depends(get_db)):
    rows = db.scalars(select(ExecutionRun).where(ExecutionRun.status == "running")).all()
    return {"active": [{"agent": r.agent_name, "phase": r.phase, "work_item_id": r.work_item_id} for r in rows]}
