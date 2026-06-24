"""Rollback orchestration at three levels: PR, ticket, full project.

Each rollback reverses created artifacts in last-created-first order and records
every step. Partial failures are tolerated: remaining steps are flagged as manual
tasks rather than aborting the whole operation.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    AuditEventType,
    ExecutionRun,
    RollbackRecord,
    WorkItem,
    WorkItemStatus,
)
from services.audit_service import audit_service
from services.github_service import get_github_service
from services.jira_service import get_jira_service
from services.knowledge_service import knowledge_service
from utils.logger import get_logger

log = get_logger("rollback_service")


class RollbackService:
    def __init__(self):
        self.gh = get_github_service()
        self.jira = get_jira_service()

    async def rollback_pr(self, db: Session, work_item_id: str, reason: str, actor: str) -> dict:
        wi = db.get(WorkItem, work_item_id)
        if not wi:
            return {"ok": False, "error": "work item not found"}
        actions: list[dict] = []
        artifacts = self._artifacts(db, wi)

        for pr in artifacts["prs"]:
            res = self.gh.close_pull_request(pr["number"])
            actions.append({"step": "close_pr", "target": pr["number"], "result": res})
        for branch in artifacts["branches"]:
            res = self.gh.delete_branch(branch)
            actions.append({"step": "delete_branch", "target": branch, "result": res})
        if wi.jira_key:
            res = await self.jira.transition_status(wi.jira_key, "In Progress")
            actions.append({"step": "jira_reopen", "target": wi.jira_key, "result": res})

        wi.status = WorkItemStatus.READY.value
        record = self._save(db, wi, "pr", reason, actor, actions)
        audit_service.record(
            db,
            event_type=AuditEventType.ROLLBACK_COMPLETED,
            actor_type="human",
            actor_id=actor,
            ticket_key=wi.jira_key,
            description=f"PR rollback: {reason}",
            output_snapshot={"actions": actions},
        )
        return {"ok": True, "level": "pr", "actions": actions, "record_id": record.id}

    async def rollback_ticket(self, db: Session, work_item_id: str, reason: str, actor: str) -> dict:
        pr_res = await self.rollback_pr(db, work_item_id, reason, actor)
        wi = db.get(WorkItem, work_item_id)
        actions = list(pr_res.get("actions", []))
        if wi.jira_key:
            res = await self.jira.cancel_issue(wi.jira_key, reason)
            actions.append({"step": "jira_cancel", "target": wi.jira_key, "result": res})
        wi.status = WorkItemStatus.CANCELLED.value
        record = self._save(db, wi, "ticket", reason, actor, actions)
        audit_service.record(
            db,
            event_type=AuditEventType.TICKET_CANCELLED,
            actor_type="human",
            actor_id=actor,
            ticket_key=wi.jira_key,
            description=f"Ticket rollback: {reason}",
            output_snapshot={"actions": actions},
        )
        return {"ok": True, "level": "ticket", "actions": actions, "record_id": record.id}

    async def rollback_project(self, db: Session, project_id: str, reason: str, actor: str) -> dict:
        knowledge_service.snapshot(db, project_id, f"pre-rollback {datetime.now(timezone.utc).isoformat()}")
        items = db.scalars(select(WorkItem).where(WorkItem.project_id == project_id)).all()
        all_actions: list[dict] = []
        partial = False
        for wi in items:
            if wi.status in {WorkItemStatus.CANCELLED.value, WorkItemStatus.ROLLED_BACK.value}:
                continue
            try:
                res = await self.rollback_ticket(db, wi.id, f"project rollback: {reason}", actor)
                all_actions.extend(res.get("actions", []))
            except Exception as exc:  # tolerate partial failure
                partial = True
                all_actions.append({"step": "manual_required", "target": wi.id, "error": str(exc)})

        record = RollbackRecord(
            project_id=project_id,
            level="project",
            rolled_back_by=actor,
            reason=reason,
            actions_taken_json=all_actions,
            status="partial" if partial else "completed",
        )
        db.add(record)
        db.commit()
        audit_service.record(
            db,
            event_type=AuditEventType.ROLLBACK_PARTIAL if partial else AuditEventType.ROLLBACK_COMPLETED,
            actor_type="human",
            actor_id=actor,
            project_id=project_id,
            description=f"Project rollback: {reason}",
            output_snapshot={"actions": all_actions},
        )
        return {"ok": True, "level": "project", "partial": partial, "actions": all_actions}

    # --------------------------------------------------------------- helpers
    def _artifacts(self, db: Session, wi: WorkItem) -> dict:
        runs = db.scalars(
            select(ExecutionRun)
            .where(ExecutionRun.work_item_id == wi.id)
            .order_by(ExecutionRun.started_at.desc())
        ).all()
        branches, prs = [], []
        for r in runs:
            out = r.output_json or {}
            if out.get("branch") and out["branch"] not in branches:
                branches.append(out["branch"])
            if out.get("pr_number"):
                prs.append({"number": out["pr_number"], "url": out.get("pr_url")})
        return {"branches": branches, "prs": prs}

    def _save(self, db: Session, wi: WorkItem, level: str, reason: str, actor: str, actions: list) -> RollbackRecord:
        record = RollbackRecord(
            work_item_id=wi.id,
            project_id=wi.project_id,
            level=level,
            rolled_back_by=actor,
            reason=reason,
            actions_taken_json=actions,
            status="completed",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record


rollback_service = RollbackService()
