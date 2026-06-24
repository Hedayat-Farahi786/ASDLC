"""SQLAlchemy ORM models — the persistent state of the ASDLC system.

Nothing is ever hard-deleted; lifecycle is expressed through status columns and
the immutable :class:`AuditEvent` log.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- enums
class WorkItemType(str, enum.Enum):
    BUG = "bug"
    FEATURE = "feature"
    CHANGE = "change"
    REFACTOR = "refactor"
    CHORE = "chore"
    STORY = "story"
    EPIC = "epic"
    TASK = "task"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class WorkItemStatus(str, enum.Enum):
    DRAFT = "draft"
    VALIDATING = "validating"
    NEEDS_CLARIFICATION = "needs_clarification"
    REJECTED = "rejected"
    DUPLICATE_BLOCKED = "duplicate_blocked"
    CONFLICT = "conflict"
    READY = "ready"
    AWAITING_GATE = "awaiting_gate"
    EXECUTING = "executing"
    NEEDS_REVIEW = "needs_review"
    IN_REVIEW = "in_review"
    ESCALATED = "escalated"
    DONE = "done"
    CANCELLED = "cancelled"
    ROLLED_BACK = "rolled_back"


class RunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"
    SKIPPED = "skipped"


class GateType(str, enum.Enum):
    PLAN = "plan"
    CODE = "code"
    PR = "pr"


class GateStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    EXPIRED = "expired"


class AuditEventType(str, enum.Enum):
    TICKET_CREATED = "TICKET_CREATED"
    TICKET_UPDATED = "TICKET_UPDATED"
    TICKET_CANCELLED = "TICKET_CANCELLED"
    AGENT_RUN_STARTED = "AGENT_RUN_STARTED"
    AGENT_RUN_COMPLETED = "AGENT_RUN_COMPLETED"
    AGENT_RUN_FAILED = "AGENT_RUN_FAILED"
    VALIDATION_PASSED = "VALIDATION_PASSED"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    VALIDATION_AUTO_CORRECTED = "VALIDATION_AUTO_CORRECTED"
    DUPLICATE_BLOCKED = "DUPLICATE_BLOCKED"
    DUPLICATE_WARNED = "DUPLICATE_WARNED"
    DUPLICATE_OVERRIDDEN = "DUPLICATE_OVERRIDDEN"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"
    CONFLICT_RESOLVED = "CONFLICT_RESOLVED"
    HUMAN_GATE_CREATED = "HUMAN_GATE_CREATED"
    HUMAN_GATE_APPROVED = "HUMAN_GATE_APPROVED"
    HUMAN_GATE_REJECTED = "HUMAN_GATE_REJECTED"
    HUMAN_GATE_EXPIRED = "HUMAN_GATE_EXPIRED"
    PR_CREATED = "PR_CREATED"
    PR_MERGED = "PR_MERGED"
    PR_CLOSED = "PR_CLOSED"
    ROLLBACK_STARTED = "ROLLBACK_STARTED"
    ROLLBACK_COMPLETED = "ROLLBACK_COMPLETED"
    ROLLBACK_PARTIAL = "ROLLBACK_PARTIAL"
    REDO_TRIGGERED = "REDO_TRIGGERED"
    REDO_COMPLETED = "REDO_COMPLETED"
    SETTINGS_CHANGED = "SETTINGS_CHANGED"
    LLM_PROVIDER_SWITCHED = "LLM_PROVIDER_SWITCHED"
    CLARIFICATION_REQUESTED = "CLARIFICATION_REQUESTED"
    CLARIFICATION_RECEIVED = "CLARIFICATION_RECEIVED"
    SPLIT_PROPOSED = "SPLIT_PROPOSED"
    SPLIT_APPROVED = "SPLIT_APPROVED"


# -------------------------------------------------------------------------- models
class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    tech_stack: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    knowledge_base: Mapped["KnowledgeBase"] = relationship(
        back_populates="project", uselist=False, cascade="all, delete-orphan"
    )
    work_items: Mapped[list["WorkItem"]] = relationship(back_populates="project")


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    context_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prd_json: Mapped[dict] = mapped_column(JSON, default=dict)
    arch_json: Mapped[dict] = mapped_column(JSON, default=dict)
    decisions_json: Mapped[list] = mapped_column(JSON, default=list)
    personas_json: Mapped[list] = mapped_column(JSON, default=list)
    feature_map_json: Mapped[dict] = mapped_column(JSON, default=dict)
    api_contracts_json: Mapped[list] = mapped_column(JSON, default=list)
    snapshots_json: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    project: Mapped[Project] = relationship(back_populates="knowledge_base")


class WorkItem(Base):
    __tablename__ = "work_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    type: Mapped[str] = mapped_column(String(32), default=WorkItemType.FEATURE.value)
    source_mode: Mapped[int] = mapped_column(Integer, default=2)  # 1 = kickoff, 2 = ongoing
    title: Mapped[str] = mapped_column(String(512), default="")
    raw_input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    enriched_json: Mapped[dict] = mapped_column(JSON, default=dict)
    validation_result_json: Mapped[dict] = mapped_column(JSON, default=dict)
    jira_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    jira_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=WorkItemStatus.DRAFT.value)
    risk_level: Mapped[str] = mapped_column(String(16), default=RiskLevel.LOW.value)
    story_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[str] = mapped_column(String(255), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    project: Mapped[Project] = relationship(back_populates="work_items")
    runs: Mapped[list["ExecutionRun"]] = relationship(back_populates="work_item")
    gates: Mapped[list["HumanGate"]] = relationship(back_populates="work_item")


class ExecutionRun(Base):
    __tablename__ = "execution_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("work_items.id"))
    run_number: Mapped[int] = mapped_column(Integer, default=1)
    agent_name: Mapped[str] = mapped_column(String(64))
    phase: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(32), default=RunStatus.PENDING.value)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    input_json: Mapped[dict] = mapped_column(JSON, default=dict)
    output_json: Mapped[dict] = mapped_column(JSON, default=dict)
    llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    langfuse_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    work_item: Mapped[WorkItem] = relationship(back_populates="runs")
    events: Mapped[list["AgentEvent"]] = relationship(back_populates="run")


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    execution_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("execution_runs.id"), nullable=True
    )
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    event_type: Mapped[str] = mapped_column(String(64))
    agent_name: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_now)

    run: Mapped[ExecutionRun | None] = relationship(back_populates="events")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_now)
    event_type: Mapped[str] = mapped_column(String(64))
    actor_type: Mapped[str] = mapped_column(String(16))  # agent | human | system
    actor_id: Mapped[str] = mapped_column(String(128))
    ticket_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    input_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    output_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    run_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_metadata: Mapped[dict] = mapped_column(JSON, default=dict)


class HumanGate(Base):
    __tablename__ = "human_gates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("work_items.id"))
    gate_type: Mapped[str] = mapped_column(String(16))
    risk_level: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default=GateStatus.PENDING.value)
    reviewer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    work_item: Mapped[WorkItem] = relationship(back_populates="gates")


class RollbackRecord(Base):
    __tablename__ = "rollback_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str | None] = mapped_column(
        ForeignKey("work_items.id"), nullable=True
    )
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    level: Mapped[str] = mapped_column(String(16), default="pr")  # pr | ticket | project
    rolled_back_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    rolled_back_by: Mapped[str] = mapped_column(String(255), default="human")
    reason: Mapped[str] = mapped_column(Text, default="")
    actions_taken_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="completed")


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("work_items.id"))
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    flags_json: Mapped[list] = mapped_column(JSON, default=list)
    recommended_action: Mapped[str] = mapped_column(String(32), default="PROCEED")
    auto_fix_applied: Mapped[dict] = mapped_column(JSON, default=dict)
    clarification_rounds: Mapped[int] = mapped_column(Integer, default=0)
    questions_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class DuplicateCheck(Base):
    __tablename__ = "duplicate_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("work_items.id"))
    candidates_json: Mapped[list] = mapped_column(JSON, default=list)
    max_similarity: Mapped[float] = mapped_column(Float, default=0.0)
    action_taken: Mapped[str] = mapped_column(String(32), default="pass")
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ConflictReport(Base):
    __tablename__ = "conflict_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_item_id: Mapped[str] = mapped_column(ForeignKey("work_items.id"))
    conflicts_json: Mapped[list] = mapped_column(JSON, default=list)
    resolution_chosen: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
