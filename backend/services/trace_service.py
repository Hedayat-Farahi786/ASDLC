"""Traceability — reconstruct the full chain from source to PR for any ticket."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    AuditEvent,
    ConflictReport,
    DuplicateCheck,
    ExecutionRun,
    HumanGate,
    RollbackRecord,
    ValidationResult,
    WorkItem,
)


class TraceService:
    @staticmethod
    def _work_item(db: Session, ticket_key: str) -> WorkItem | None:
        wi = db.scalar(select(WorkItem).where(WorkItem.jira_key == ticket_key))
        if wi:
            return wi
        # also allow lookup by internal id
        return db.get(WorkItem, ticket_key)

    @staticmethod
    def build_chain(db: Session, ticket_key: str) -> dict:
        wi = TraceService._work_item(db, ticket_key)
        if not wi:
            return {"found": False, "ticket_key": ticket_key}

        runs = db.scalars(
            select(ExecutionRun)
            .where(ExecutionRun.work_item_id == wi.id)
            .order_by(ExecutionRun.started_at.asc(), ExecutionRun.run_number.asc())
        ).all()
        gates = db.scalars(
            select(HumanGate).where(HumanGate.work_item_id == wi.id).order_by(HumanGate.created_at.asc())
        ).all()
        validation = db.scalars(
            select(ValidationResult)
            .where(ValidationResult.work_item_id == wi.id)
            .order_by(ValidationResult.created_at.asc())
        ).all()
        dupes = db.scalars(
            select(DuplicateCheck).where(DuplicateCheck.work_item_id == wi.id)
        ).all()
        conflicts = db.scalars(
            select(ConflictReport).where(ConflictReport.work_item_id == wi.id)
        ).all()
        rollbacks = db.scalars(
            select(RollbackRecord).where(RollbackRecord.work_item_id == wi.id)
        ).all()
        audits = db.scalars(
            select(AuditEvent)
            .where(AuditEvent.ticket_key == (wi.jira_key or ""))
            .order_by(AuditEvent.timestamp.asc())
        ).all()

        timeline = []
        for r in runs:
            duration = None
            if r.completed_at and r.started_at:
                duration = int((r.completed_at - r.started_at).total_seconds() * 1000)
            timeline.append(
                {
                    "node": r.agent_name,
                    "phase": r.phase,
                    "run_number": r.run_number,
                    "status": r.status,
                    "tool": (r.output_json or {}).get("tool_used"),
                    "langfuse_trace_id": r.langfuse_trace_id,
                    "llm_provider": r.llm_provider,
                    "llm_model": r.llm_model,
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "duration_ms": duration,
                    "input_summary": _summary(r.input_json),
                    "output_summary": _summary(r.output_json),
                    "input": r.input_json,
                    "output": r.output_json,
                    "feedback": r.feedback,
                }
            )

        return {
            "found": True,
            "ticket_key": wi.jira_key or wi.id,
            "internal_id": wi.id,
            "title": wi.title,
            "type": wi.type,
            "status": wi.status,
            "risk_level": wi.risk_level,
            "source_mode": wi.source_mode,
            "jira_url": wi.jira_url,
            "story_points": wi.story_points,
            "raw_input": wi.raw_input_json,
            "enriched": wi.enriched_json,
            "source": _source_block(wi),
            "validation": [
                {
                    "is_valid": v.is_valid,
                    "confidence": v.confidence,
                    "flags": v.flags_json,
                    "recommended_action": v.recommended_action,
                    "auto_fix": v.auto_fix_applied,
                    "clarification_rounds": v.clarification_rounds,
                    "questions": v.questions_json,
                    "at": v.created_at.isoformat(),
                }
                for v in validation
            ],
            "duplicate_checks": [
                {
                    "max_similarity": d.max_similarity,
                    "action": d.action_taken,
                    "candidates": d.candidates_json,
                    "override_reason": d.override_reason,
                }
                for d in dupes
            ],
            "conflicts": [
                {
                    "conflicts": c.conflicts_json,
                    "resolution": c.resolution_chosen,
                    "resolved_by": c.resolved_by,
                }
                for c in conflicts
            ],
            "gates": [
                {
                    "gate_type": g.gate_type,
                    "risk_level": g.risk_level,
                    "status": g.status,
                    "reviewer_id": g.reviewer_id,
                    "decision": g.decision,
                    "feedback": g.feedback,
                    "created_at": g.created_at.isoformat() if g.created_at else None,
                    "expires_at": g.expires_at.isoformat() if g.expires_at else None,
                    "content": g.content_json,
                }
                for g in gates
            ],
            "timeline": timeline,
            "redo_history": [
                {"run_number": r.run_number, "agent": r.agent_name, "status": r.status, "feedback": r.feedback}
                for r in runs
                if r.run_number > 1
            ],
            "rollbacks": [
                {"level": rb.level, "reason": rb.reason, "actions": rb.actions_taken_json, "status": rb.status}
                for rb in rollbacks
            ],
            "audit": [
                {
                    "event_type": a.event_type,
                    "actor": f"{a.actor_type}:{a.actor_id}",
                    "description": a.description,
                    "at": a.timestamp.isoformat(),
                    "langfuse_trace_id": a.langfuse_trace_id,
                }
                for a in audits
            ],
        }


def _summary(data: dict | None) -> str:
    if not data:
        return ""
    for key in ("summary", "title", "message", "status", "note"):
        if isinstance(data, dict) and data.get(key):
            return str(data[key])[:160]
    import json

    return json.dumps(data, default=str)[:160]


def _source_block(wi: WorkItem) -> dict:
    raw = wi.raw_input_json or {}
    if wi.source_mode == 1:
        return {
            "mode": "kickoff",
            "transcript_lines": raw.get("source_lines", []),
            "origin": raw.get("origin", "uploaded knowledge"),
        }
    return {
        "mode": "ongoing",
        "form_submission": raw,
    }


trace_service = TraceService()
