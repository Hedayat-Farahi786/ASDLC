"""Knowledge Base read API."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Project
from services.knowledge_service import knowledge_service

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/projects")
async def list_projects(db: Session = Depends(get_db)):
    projects = db.scalars(select(Project).order_by(Project.created_at.desc())).all()
    return {"projects": [{"id": p.id, "name": p.name, "status": p.status, "created_at": p.created_at.isoformat()} for p in projects]}


@router.get("/{project_id}")
async def get_knowledge(project_id: str, db: Session = Depends(get_db)):
    kb = knowledge_service.get_kb(db, project_id)
    if not kb:
        return {"error": "not found"}
    return {
        "project_id": project_id,
        "context": kb.context_json,
        "prd": kb.prd_json,
        "architecture": kb.arch_json,
        "decisions": kb.decisions_json,
        "personas": kb.personas_json,
        "feature_map": kb.feature_map_json,
        "api_contracts": kb.api_contracts_json,
        "snapshots": [{"label": s.get("label"), "at": s.get("at")} for s in (kb.snapshots_json or [])],
        "updated_at": kb.updated_at.isoformat() if kb.updated_at else None,
    }


@router.get("")
async def default_knowledge(db: Session = Depends(get_db)):
    proj = knowledge_service.get_default_project(db)
    return await get_knowledge(proj.id, db)
