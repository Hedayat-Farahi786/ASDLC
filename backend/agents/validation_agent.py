"""ValidationAgent — CrewAI 'QA Gatekeeper'. ALWAYS runs first."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import AuditEventType, RunStatus, ValidationResult
from services.audit_service import audit_service
from services.knowledge_service import knowledge_service
from utils.prompt_templates import VALIDATION_SYSTEM, get_prompt

_VALID_ACTIONS = {
    "PROCEED",
    "AUTO_CORRECT",
    "REQUEST_CLARIFICATION",
    "REJECT",
    "SPLIT_REQUIRED",
    "CONFLICT",
    "DUPLICATE",
}

_SCHEMA = {
    "is_valid": "boolean",
    "confidence": "number 0..1",
    "flags": [
        {"flag": "UNCLEAR|CONTRADICTORY|OUT_OF_SCOPE|ALREADY_EXISTS|NOT_A_TASK|UNKNOWN_REFERENCE|TOO_LARGE|DUPLICATE|MISSING_REPRO|ARCHITECTURE_VIOLATION|AMBIGUOUS_SCOPE|WRONG_TYPE",
         "severity": "LOW|MEDIUM|HIGH",
         "explanation": "string"}
    ],
    "recommended_action": "PROCEED|AUTO_CORRECT|REQUEST_CLARIFICATION|REJECT|SPLIT_REQUIRED|CONFLICT|DUPLICATE",
    "auto_correction": {"title": "string or null", "description": "string or null", "wrong_type_to": "string or null"},
    "clarification_questions": ["string (max 3)"],
    "split_proposal": [{"title": "string", "description": "string"}],
    "reasoning": "string",
}


class ValidationAgent(BaseAgent):
    name = "ValidationAgent"
    phase = "validation"
    tool_used = "knowledge_service.get_context"

    async def run(self, ctx: AgentRunContext, work_item_input: dict, clarification_round: int = 0) -> dict:
        await self.emit(ctx, "Validating input quality and scope", event="agent_action")
        run = self.start_run(ctx, {"input": work_item_input, "round": clarification_round})

        context = knowledge_service.get_context(ctx.db, ctx.project_id) if ctx.project_id else {}
        system = await get_prompt("validation_system", VALIDATION_SYSTEM)
        import json

        user = (
            f"WORK ITEM (round {clarification_round}):\n{json.dumps(work_item_input)[:5000]}\n\n"
            f"PROJECT KNOWLEDGE BASE CONTEXT (for scope/existence checks):\n{json.dumps(context, default=str)[:6000]}"
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        action = result.get("recommended_action", "PROCEED")
        if action not in _VALID_ACTIONS:
            action = "PROCEED"
            result["recommended_action"] = action
        result["clarification_round"] = clarification_round

        # persist ValidationResult
        vr = ValidationResult(
            work_item_id=ctx.work_item.id if ctx.work_item else None,
            is_valid=bool(result.get("is_valid", action in {"PROCEED", "AUTO_CORRECT"})),
            confidence=float(result.get("confidence", 0.5) or 0.5),
            flags_json=result.get("flags", []),
            recommended_action=action,
            auto_fix_applied=result.get("auto_correction") or {},
            clarification_rounds=clarification_round,
            questions_json=result.get("clarification_questions", []),
        )
        ctx.db.add(vr)
        ctx.db.commit()

        passed = action in {"PROCEED", "AUTO_CORRECT"}
        audit_service.record(
            ctx.db,
            event_type=AuditEventType.VALIDATION_PASSED if passed else AuditEventType.VALIDATION_FAILED,
            actor_type="agent",
            actor_id=self.name,
            ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
            project_id=ctx.project_id,
            description=f"Validation → {action}",
            output_snapshot=result,
        )

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)

        status_map = {
            "PROCEED": ("completed", "Input is valid"),
            "AUTO_CORRECT": ("completed", "Auto-correction proposed"),
            "REQUEST_CLARIFICATION": ("awaiting_human", "Clarification required"),
            "REJECT": ("failed", "Rejected"),
            "SPLIT_REQUIRED": ("blocked", "Split required"),
            "CONFLICT": ("blocked", "Conflict detected"),
            "DUPLICATE": ("blocked", "Possible duplicate"),
        }
        st, label = status_map.get(action, ("completed", action))
        ev = "validation_failed" if not passed else "agent_action"
        if action == "REQUEST_CLARIFICATION":
            ev = "clarification_needed"
        elif action == "AUTO_CORRECT":
            ev = "auto_correction_proposed"
        elif action == "SPLIT_REQUIRED":
            ev = "split_proposed"
        await self.emit(
            ctx,
            label,
            status=st,
            event=ev,
            detail=result.get("reasoning", "")[:200],
            requires_action=action in {"REQUEST_CLARIFICATION", "SPLIT_REQUIRED", "AUTO_CORRECT"},
            extra={"validation": result},
        )
        return result
