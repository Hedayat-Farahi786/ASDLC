"""ASDLC orchestrator.

Drives the three pipelines (kickoff, mode-2 intake, execution) over the custom
async agents. CrewAI supplies the role/agent abstraction and LangChain-callback
tracing; this orchestrator owns the *conditional* control flow that a plain
sequential Crew cannot express on its own — validation branching, risk-based
human gates, review-severity loops, QA retries and redo accounting.

Each pipeline run is a single LangFuse *session* (``session_id``); every agent's
LLM calls are nested traces inside that session.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from agents.architect_agent import ArchitectAgent
from agents.base import AgentRunContext
from agents.builder_agent import BuilderAgent
from agents.conflict_agent import ConflictAgent
from agents.duplicate_agent import DuplicateAgent
from agents.impact_agent import ImpactAgent
from agents.intake_agent import IntakeAgent
from agents.jira_agent import JiraAgent
from agents.planner_agent import PlannerAgent
from agents.pr_agent import PRAgent
from agents.qa_agent import QAAgent
from agents.requirements_agent import RequirementsAgent
from agents.review_agent import ReviewAgent
from agents.story_point_agent import StoryPointAgent
from agents.triage_agent import TriageAgent
from agents.validation_agent import ValidationAgent
from config import settings
from models import (
    AuditEventType,
    GateStatus,
    GateType,
    HumanGate,
    RiskLevel,
    WorkItem,
    WorkItemStatus,
)
from services.audit_service import audit_service
from services.knowledge_service import knowledge_service
from services.llm_service import get_llm_provider, langfuse
from utils.logger import get_logger
from ws import broadcast

log = get_logger("orchestrator")

# Optional CrewAI symbols (role abstraction); pipelines run even if absent.
try:  # pragma: no cover - optional heavy dep
    from crewai import Agent as CrewAgent  # type: ignore
    from crewai import Crew, Process, Task  # type: ignore

    CREWAI = True
except Exception:
    CREWAI = False


class ASDLCOrchestrator:
    def __init__(self):
        self.llm = get_llm_provider()

    def new_session(self) -> str:
        return f"sess_{uuid.uuid4().hex[:16]}"

    # ----------------------------------------------------------------- CrewAI defs
    def _crew_llm(self):
        return self.llm.get_crewai_llm()

    def get_kickoff_crew(self, project_context: dict):
        """Build a CrewAI Crew describing the kickoff roles (when CrewAI present)."""
        if not CREWAI:
            return None
        llm = self._crew_llm()
        roles = [
            ("Intake Analyst", "Extract a structured ProjectContext from raw knowledge."),
            ("Product Manager", "Generate PRD and user stories."),
            ("Software Architect", "Design the system and data models."),
            ("Senior Engineering Lead", "Estimate stories in Fibonacci points."),
            ("Jira Project Manager", "Create the Epic→Story→Task backlog."),
        ]
        agents = [CrewAgent(role=r, goal=g, backstory=g, llm=llm, verbose=True) for r, g in roles]
        tasks = [Task(description=g, agent=a, expected_output="structured artifact") for a, (_, g) in zip(agents, roles)]
        return Crew(agents=agents, tasks=tasks, process=Process.sequential, verbose=True)

    def get_mode2_crew(self, work_item: dict):
        if not CREWAI:
            return None
        llm = self._crew_llm()
        roles = [
            ("QA Gatekeeper", "Validate input quality and scope."),
            ("Systems Analyst", "Detect conflicts."),
            ("Product Manager", "Triage and enrich."),
            ("Senior Engineer", "Assess impact and risk."),
            ("Jira Administrator", "Create the ticket."),
        ]
        agents = [CrewAgent(role=r, goal=g, backstory=g, llm=llm, verbose=True) for r, g in roles]
        tasks = [Task(description=g, agent=a, expected_output="structured result") for a, (_, g) in zip(agents, roles)]
        return Crew(agents=agents, tasks=tasks, process=Process.sequential, verbose=True)

    def get_execution_crew(self, ticket: dict, risk_level: str):
        if not CREWAI:
            return None
        llm = self._crew_llm()
        roles = [
            ("Project Manager", "Create the implementation plan."),
            ("Autonomous Engineer", "Write code and tests."),
            ("Senior Code Reviewer", "Critique the diff."),
            ("QA Engineer", "Validate tests and coverage."),
            ("Release Manager", "Open the pull request."),
        ]
        agents = [CrewAgent(role=r, goal=g, backstory=g, llm=llm, verbose=True) for r, g in roles]
        tasks = [Task(description=g, agent=a, expected_output="artifact") for a, (_, g) in zip(agents, roles)]
        return Crew(agents=agents, tasks=tasks, process=Process.sequential, verbose=True)

    # ----------------------------------------------------------------- MODE 1
    async def run_kickoff(self, db: Session, project_id: str, sources: list[dict]) -> dict:
        session_id = self.new_session()
        ctx = AgentRunContext(db, session_id=session_id, project_id=project_id, mode="kickoff")
        await broadcast({"event": "agent_action", "mode": "kickoff", "agent": "Orchestrator", "action": "Kickoff pipeline started", "status": "in_progress"})

        with _trace("kickoff_pipeline", session_id):
            project_context = await IntakeAgent(self.llm).run(ctx, sources)
            knowledge_service.update_kb(
                db, project_id,
                context_json=project_context,
                personas_json=project_context.get("stakeholders", []),
            )
            requirements = await RequirementsAgent(self.llm).run(ctx, project_context)
            knowledge_service.update_kb(
                db, project_id,
                prd_json=requirements.get("prd", {}),
                personas_json=requirements.get("personas", []),
                feature_map_json={"features": requirements.get("features", [])},
            )
            architecture = await ArchitectAgent(self.llm).run(ctx, requirements)
            knowledge_service.update_kb(
                db, project_id,
                arch_json=architecture,
                decisions_json=architecture.get("decisions", []),
                api_contracts_json=architecture.get("api_endpoints", []),
            )
            estimated = await StoryPointAgent(self.llm).run(ctx, requirements.get("user_stories", []))
            backlog = await JiraAgent(self.llm).run(ctx, requirements, estimated.get("stories", []))

        await broadcast({"event": "pipeline_complete", "mode": "kickoff", "agent": "Orchestrator", "action": "Kickoff complete", "status": "completed"})
        return {
            "session_id": session_id,
            "project_context": project_context,
            "requirements": requirements,
            "architecture": architecture,
            "backlog": backlog,
        }

    # ----------------------------------------------------------------- MODE 2
    async def run_mode2(self, db: Session, work_item: WorkItem, clarification_answers: dict | None = None) -> dict:
        session_id = self.new_session()
        ctx = AgentRunContext(db, session_id=session_id, project_id=work_item.project_id, work_item=work_item, mode="ongoing")
        raw = dict(work_item.raw_input_json or {})
        if clarification_answers:
            raw.setdefault("clarifications", []).append(clarification_answers)
            work_item.raw_input_json = raw
            db.commit()

        work_item.status = WorkItemStatus.VALIDATING.value
        db.commit()

        with _trace("mode2_pipeline", session_id):
            # 1) Validation ALWAYS first
            rounds = int(raw.get("_clarification_rounds", 0))
            validation = await ValidationAgent(self.llm).run(ctx, raw, clarification_round=rounds)
            action = validation.get("recommended_action", "PROCEED")

            if action == "REJECT":
                work_item.status = WorkItemStatus.REJECTED.value
                work_item.validation_result_json = validation
                db.commit()
                return {"stopped": True, "reason": "rejected", "validation": validation, "session_id": session_id}

            if action == "REQUEST_CLARIFICATION":
                if rounds >= 2:
                    work_item.status = WorkItemStatus.ESCALATED.value
                    db.commit()
                    return {"stopped": True, "reason": "max_clarifications", "validation": validation, "session_id": session_id}
                work_item.status = WorkItemStatus.NEEDS_CLARIFICATION.value
                work_item.validation_result_json = validation
                db.commit()
                audit_service.record(db, event_type=AuditEventType.CLARIFICATION_REQUESTED, actor_type="agent", actor_id="ValidationAgent", ticket_key=work_item.jira_key, project_id=work_item.project_id, description="Clarification requested", output_snapshot=validation)
                return {"stopped": True, "reason": "needs_clarification", "questions": validation.get("clarification_questions", []), "validation": validation, "session_id": session_id}

            if action == "SPLIT_REQUIRED":
                work_item.status = WorkItemStatus.NEEDS_CLARIFICATION.value
                db.commit()
                audit_service.record(db, event_type=AuditEventType.SPLIT_PROPOSED, actor_type="agent", actor_id="ValidationAgent", ticket_key=work_item.jira_key, project_id=work_item.project_id, description="Split proposed", output_snapshot=validation)
                return {"stopped": True, "reason": "split_required", "split_proposal": validation.get("split_proposal", []), "validation": validation, "session_id": session_id}

            if action == "AUTO_CORRECT":
                correction = validation.get("auto_correction") or {}
                if correction.get("title"):
                    raw["title"] = correction["title"]
                if correction.get("description"):
                    raw["description"] = correction["description"]
                work_item.raw_input_json = raw
                db.commit()
                audit_service.record(db, event_type=AuditEventType.VALIDATION_AUTO_CORRECTED, actor_type="agent", actor_id="ValidationAgent", ticket_key=work_item.jira_key, project_id=work_item.project_id, description="Auto-correction applied", output_snapshot=correction)

            # 2) Duplicate detection
            dup = await DuplicateAgent(self.llm).run(ctx, raw)
            if dup["action"] == "block" and not raw.get("_duplicate_overridden"):
                work_item.status = WorkItemStatus.DUPLICATE_BLOCKED.value
                db.commit()
                return {"stopped": True, "reason": "duplicate_blocked", "duplicate": dup, "session_id": session_id}

            # 3) Conflict detection
            conflict = await ConflictAgent(self.llm).run(ctx, raw)
            if conflict.get("has_conflicts"):
                work_item.status = WorkItemStatus.CONFLICT.value
                db.commit()
                return {"stopped": True, "reason": "conflict", "conflict": conflict, "duplicate": dup, "session_id": session_id}

            # 4) Triage / enrich
            enriched = await TriageAgent(self.llm).run(ctx, raw)
            # 5) Impact / risk / points
            impact = await ImpactAgent(self.llm).run(ctx, enriched)
            # 6) Create ticket
            ticket = await TicketAgent_run(self, ctx, enriched, impact)

        db.refresh(work_item)
        result = {
            "session_id": session_id,
            "validation": validation,
            "duplicate": dup,
            "conflict": conflict,
            "enriched": enriched,
            "impact": impact,
            "ticket": ticket,
            "risk_level": work_item.risk_level,
            "work_item_id": work_item.id,
        }
        # auto-execute if policy allows
        if settings.auto_execute(work_item.risk_level):
            exec_res = await self.run_execution(db, work_item.id)
            result["execution"] = exec_res
        else:
            await broadcast({"event": "gate_required", "mode": "ongoing", "agent": "Orchestrator", "ticket": work_item.jira_key, "risk_level": work_item.risk_level, "status": "awaiting_human", "action": "Awaiting human gate before execution", "requires_action": True, "action_url": f"/review?ticket={work_item.jira_key}"})
        return result

    # ----------------------------------------------------------------- EXECUTION
    async def run_execution(self, db: Session, work_item_id: str, redo_phase: str | None = None) -> dict:
        wi = db.get(WorkItem, work_item_id)
        if not wi:
            return {"error": "work item not found"}
        session_id = self.new_session()
        ctx = AgentRunContext(db, session_id=session_id, project_id=wi.project_id, work_item=wi, mode="execution", run_number=_next_run(db, wi))
        wi.status = WorkItemStatus.EXECUTING.value
        db.commit()
        risk = wi.risk_level

        with _trace("execution_pipeline", session_id):
            # --- Plan
            plan = await PlannerAgent(self.llm).run(ctx)
            # Gate: Medium+ → plan approval
            if _needs_gate(risk, GateType.PLAN):
                gate = self._create_gate(db, wi, GateType.PLAN, risk, {"plan": plan})
                await _emit_gate(wi, GateType.PLAN, risk)
                return {"paused": True, "gate": "plan", "gate_id": gate.id, "plan": plan, "session_id": session_id, "work_item_id": wi.id}

            return await self._execute_from_build(db, ctx, wi, plan)

        # unreachable

    async def resume_after_gate(self, db: Session, gate_id: str, approved: bool, reviewer: str, feedback: str) -> dict:
        gate = db.get(HumanGate, gate_id)
        if not gate:
            return {"error": "gate not found"}
        wi = db.get(WorkItem, gate.work_item_id)
        gate.reviewer_id = reviewer
        gate.reviewed_at = datetime.now(timezone.utc)
        gate.feedback = feedback
        gate.decision = "approved" if approved else "changes_requested"
        gate.status = GateStatus.APPROVED.value if approved else GateStatus.CHANGES_REQUESTED.value
        db.commit()
        audit_service.record(
            db,
            event_type=AuditEventType.HUMAN_GATE_APPROVED if approved else AuditEventType.HUMAN_GATE_REJECTED,
            actor_type="human", actor_id=reviewer, ticket_key=wi.jira_key, project_id=wi.project_id,
            description=f"{gate.gate_type} gate {'approved' if approved else 'changes requested'}", output_snapshot={"feedback": feedback},
        )

        session_id = self.new_session()
        ctx = AgentRunContext(db, session_id=session_id, project_id=wi.project_id, work_item=wi, mode="execution", run_number=_next_run(db, wi))

        if not approved:
            # changes requested → redo the gated phase with feedback
            wi.status = WorkItemStatus.EXECUTING.value
            db.commit()
            if gate.gate_type == GateType.PLAN.value:
                with _trace("execution_replan", session_id):
                    plan = await PlannerAgent(self.llm).run(ctx, feedback=feedback)
                new_gate = self._create_gate(db, wi, GateType.PLAN, wi.risk_level, {"plan": plan})
                await _emit_gate(wi, GateType.PLAN, wi.risk_level)
                return {"paused": True, "gate": "plan", "gate_id": new_gate.id, "plan": plan}
            # code/pr changes requested → rebuild
            plan = (gate.content_json or {}).get("plan", ctx.scratch.get("plan", {}))
            with _trace("execution_rebuild", session_id):
                return await self._execute_from_build(db, ctx, wi, plan, review_feedback=feedback)

        # approved
        plan = (gate.content_json or {}).get("plan", {})
        with _trace("execution_resume", session_id):
            if gate.gate_type == GateType.PLAN.value:
                return await self._execute_from_build(db, ctx, wi, plan)
            if gate.gate_type == GateType.CODE.value:
                build = (gate.content_json or {}).get("build", {})
                review = (gate.content_json or {}).get("review", {})
                qa = (gate.content_json or {}).get("qa", {})
                return await self._finalise_pr(db, ctx, wi, build, review, qa)
            if gate.gate_type == GateType.PR.value:
                payload = gate.content_json or {}
                return await self._finalise_pr(db, ctx, wi, payload.get("build", {}), payload.get("review", {}), payload.get("qa", {}), skip_pr_gate=True)
        return {"resumed": True}

    # --------------------------------------------------------------- inner stages
    async def _execute_from_build(self, db, ctx, wi, plan, review_feedback: str | None = None) -> dict:
        builder = BuilderAgent(self.llm)
        build = await builder.run(ctx, plan, feedback=review_feedback)

        # Review with one HIGH-severity builder redo
        review = await ReviewAgent(self.llm).run(ctx, plan, build)
        if review.get("highest_severity") == "HIGH":
            audit_service.record(db, event_type=AuditEventType.REDO_TRIGGERED, actor_type="agent", actor_id="ReviewAgent", ticket_key=wi.jira_key, project_id=wi.project_id, description="HIGH severity → builder redo", output_snapshot=review)
            await broadcast({"event": "redo_started", "mode": "execution", "agent": "ReviewAgent", "ticket": wi.jira_key, "status": "in_progress", "action": "HIGH severity finding — rebuilding"})
            build = await builder.run(ctx, plan, feedback=review.get("summary"))
            review = await ReviewAgent(self.llm).run(ctx, plan, build)

        # QA with one retry
        qa = await QAAgent(self.llm).run(ctx, build)
        if not qa.get("passed"):
            await broadcast({"event": "redo_started", "mode": "execution", "agent": "QAAgent", "ticket": wi.jira_key, "status": "in_progress", "action": "QA failed — retrying build"})
            build = await builder.run(ctx, plan, feedback=qa.get("remediation"))
            qa = await QAAgent(self.llm).run(ctx, build)
            if not qa.get("passed"):
                wi.status = WorkItemStatus.NEEDS_REVIEW.value
                db.commit()
                await broadcast({"event": "critical_alert", "mode": "execution", "agent": "QAAgent", "ticket": wi.jira_key, "status": "needs_review", "action": "QA failed twice — escalated", "requires_action": True, "action_url": f"/review?ticket={wi.jira_key}"})
                if _next_run(db, wi) > settings.MAX_AGENT_REDO_ATTEMPTS:
                    wi.status = WorkItemStatus.ESCALATED.value
                    db.commit()
                return {"escalated": True, "reason": "qa_failed_twice", "build": build, "review": review, "qa": qa}

        # Gate: High/Critical → code diff review before PR
        if _needs_gate(wi.risk_level, GateType.CODE):
            gate = self._create_gate(db, wi, GateType.CODE, wi.risk_level, {"build": build, "review": review, "qa": qa, "plan": plan})
            await _emit_gate(wi, GateType.CODE, wi.risk_level)
            return {"paused": True, "gate": "code", "gate_id": gate.id, "build": build, "review": review, "qa": qa}

        return await self._finalise_pr(db, ctx, wi, build, review, qa)

    async def _finalise_pr(self, db, ctx, wi, build, review, qa, skip_pr_gate: bool = False) -> dict:
        # Gate: Critical → PR approval before opening
        if not skip_pr_gate and _needs_gate(wi.risk_level, GateType.PR):
            gate = self._create_gate(db, wi, GateType.PR, wi.risk_level, {"build": build, "review": review, "qa": qa})
            await _emit_gate(wi, GateType.PR, wi.risk_level)
            return {"paused": True, "gate": "pr", "gate_id": gate.id}

        pr = await PRAgent(self.llm).run(ctx, build, review, qa)
        wi.status = WorkItemStatus.IN_REVIEW.value
        db.commit()
        return {"completed": True, "build": build, "review": review, "qa": qa, "pr": pr}

    # --------------------------------------------------------------- gates
    def _create_gate(self, db, wi, gate_type: GateType, risk: str, content: dict) -> HumanGate:
        expires = None
        if risk == RiskLevel.MEDIUM.value:
            expires = datetime.now(timezone.utc) + timedelta(hours=settings.HUMAN_GATE_EXPIRY_HOURS)
        gate = HumanGate(
            work_item_id=wi.id,
            gate_type=gate_type.value,
            risk_level=risk,
            status=GateStatus.PENDING.value,
            content_json=content,
            expires_at=expires,
        )
        db.add(gate)
        wi.status = WorkItemStatus.AWAITING_GATE.value
        db.commit()
        db.refresh(gate)
        audit_service.record(db, event_type=AuditEventType.HUMAN_GATE_CREATED, actor_type="agent", actor_id="Orchestrator", ticket_key=wi.jira_key, project_id=wi.project_id, description=f"{gate_type.value} gate created ({risk})", output_snapshot={"gate_id": gate.id})
        return gate


# ---------------------------------------------------------------------- helpers
def _next_run(db: Session, wi: WorkItem) -> int:
    from sqlalchemy import func, select

    from models import ExecutionRun

    n = db.scalar(select(func.max(ExecutionRun.run_number)).where(ExecutionRun.work_item_id == wi.id))
    return (n or 0) + 1


def _needs_gate(risk: str, gate: GateType) -> bool:
    risk = (risk or "low").lower()
    if settings.auto_execute(risk):
        return False
    rules = {
        GateType.PLAN: {"medium", "high", "critical"},
        GateType.CODE: {"high", "critical"},
        GateType.PR: {"critical"},
    }
    return risk in rules[gate]


async def _emit_gate(wi: WorkItem, gate: GateType, risk: str):
    await broadcast({
        "event": "gate_required", "mode": "execution", "agent": "Orchestrator",
        "ticket": wi.jira_key, "risk_level": risk, "status": "awaiting_human",
        "action": f"{gate.value.title()} approval required", "requires_action": True,
        "action_url": f"/review?ticket={wi.jira_key}",
    })


async def TicketAgent_run(orch, ctx, enriched, impact):
    # local import avoids a cycle at module import time
    from agents.ticket_agent import TicketAgent

    return await TicketAgent(orch.llm).run(ctx, enriched, impact)


class _trace:
    """Context manager opening a LangFuse trace for a pipeline run (no-op safe)."""

    def __init__(self, name: str, session_id: str):
        self.name = name
        self.session_id = session_id
        self._cm = None

    def __enter__(self):
        try:
            self._cm = langfuse.trace(name=self.name, session_id=self.session_id)
            return self._cm.__enter__() if hasattr(self._cm, "__enter__") else self._cm
        except Exception:
            return None

    def __exit__(self, *exc):
        try:
            if self._cm and hasattr(self._cm, "__exit__"):
                self._cm.__exit__(*exc)
            langfuse.flush()
        except Exception:
            pass
        return False


_orchestrator: ASDLCOrchestrator | None = None


def get_orchestrator() -> ASDLCOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = ASDLCOrchestrator()
    return _orchestrator
