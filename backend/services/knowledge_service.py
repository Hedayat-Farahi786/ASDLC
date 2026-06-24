"""Knowledge Base CRUD — the persistent project memory used by every agent."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import KnowledgeBase, Project
from utils.logger import get_logger

log = get_logger("knowledge_service")


class KnowledgeService:
    @staticmethod
    def get_or_create_project(db: Session, name: str, tech_stack: dict | None = None) -> Project:
        proj = db.scalar(select(Project).where(Project.name == name))
        if proj:
            return proj
        proj = Project(name=name, tech_stack=tech_stack or {})
        db.add(proj)
        db.flush()
        kb = KnowledgeBase(project_id=proj.id)
        db.add(kb)
        db.commit()
        db.refresh(proj)
        return proj

    @staticmethod
    def get_default_project(db: Session) -> Project:
        proj = db.scalar(select(Project).order_by(Project.created_at.asc()))
        if proj:
            return proj
        return KnowledgeService.get_or_create_project(db, "Default Project")

    @staticmethod
    def get_kb(db: Session, project_id: str) -> KnowledgeBase | None:
        return db.scalar(select(KnowledgeBase).where(KnowledgeBase.project_id == project_id))

    @staticmethod
    def update_kb(db: Session, project_id: str, **fields: Any) -> KnowledgeBase:
        kb = KnowledgeService.get_kb(db, project_id)
        if kb is None:
            kb = KnowledgeBase(project_id=project_id)
            db.add(kb)
            db.flush()
        for key, value in fields.items():
            if hasattr(kb, key) and value is not None:
                setattr(kb, key, value)
        db.commit()
        db.refresh(kb)
        return kb

    @staticmethod
    def get_context(db: Session, project_id: str) -> dict:
        """Compact context bundle passed to agents for scope/validation checks."""
        kb = KnowledgeService.get_kb(db, project_id)
        if not kb:
            return {}
        return {
            "context": kb.context_json,
            "prd": kb.prd_json,
            "architecture": kb.arch_json,
            "decisions": kb.decisions_json,
            "personas": kb.personas_json,
            "feature_map": kb.feature_map_json,
            "api_contracts": kb.api_contracts_json,
        }

    @staticmethod
    def get_decisions(db: Session, project_id: str) -> list:
        kb = KnowledgeService.get_kb(db, project_id)
        return kb.decisions_json if kb else []

    @staticmethod
    def snapshot(db: Session, project_id: str, label: str) -> KnowledgeBase:
        """Append a point-in-time snapshot (used before project rollback)."""
        kb = KnowledgeService.get_kb(db, project_id)
        if not kb:
            return KnowledgeService.update_kb(db, project_id)
        import copy
        from datetime import datetime, timezone

        snaps = list(kb.snapshots_json or [])
        snaps.append(
            {
                "label": label,
                "at": datetime.now(timezone.utc).isoformat(),
                "context": copy.deepcopy(kb.context_json),
                "prd": copy.deepcopy(kb.prd_json),
                "arch": copy.deepcopy(kb.arch_json),
            }
        )
        kb.snapshots_json = snaps
        db.commit()
        db.refresh(kb)
        return kb


knowledge_service = KnowledgeService()
