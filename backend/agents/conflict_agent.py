"""ConflictAgent — CrewAI 'Systems Analyst' + GitHub → conflict detection."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import AuditEventType, ConflictReport, RunStatus
from services.audit_service import audit_service
from services.github_service import get_github_service
from services.knowledge_service import knowledge_service
from utils.prompt_templates import CONFLICT_SYSTEM, get_prompt

_SCHEMA = {
    "has_conflicts": "boolean",
    "conflicts": [
        {
            "type": "overlapping_files|contradictory_direction|architecture_violation",
            "description": "string",
            "evidence": "string",
            "severity": "LOW|MEDIUM|HIGH",
        }
    ],
    "resolution_options": [{"option": "string", "tradeoff": "string"}],
    "reasoning": "string",
}


class ConflictAgent(BaseAgent):
    name = "ConflictAgent"
    phase = "conflict"
    tool_used = "github_service.get_open_prs"

    async def run(self, ctx: AgentRunContext, work_item_input: dict) -> dict:
        await self.emit(ctx, "Detecting conflicts with open work and decisions")
        run = self.start_run(ctx, {"input": work_item_input})

        gh = get_github_service()
        open_prs = gh.get_open_prs()
        file_diffs = gh.get_file_diffs()
        decisions = knowledge_service.get_decisions(ctx.db, ctx.project_id) if ctx.project_id else []

        system = await get_prompt("conflict_system", CONFLICT_SYSTEM)
        import json

        user = (
            f"WORK ITEM:\n{json.dumps(work_item_input)[:3000]}\n\n"
            f"OPEN PRs (head → files):\n{json.dumps(file_diffs)[:3000]}\n\n"
            f"PR TITLES:\n{json.dumps([p.get('title') for p in open_prs])[:1500]}\n\n"
            f"ARCHITECTURE DECISIONS:\n{json.dumps(decisions, default=str)[:2500]}"
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        has = bool(result.get("has_conflicts"))

        cr = ConflictReport(
            work_item_id=ctx.work_item.id if ctx.work_item else None,
            conflicts_json=result.get("conflicts", []),
        )
        ctx.db.add(cr)
        ctx.db.commit()

        if has:
            audit_service.record(
                ctx.db,
                event_type=AuditEventType.CONFLICT_DETECTED,
                actor_type="agent",
                actor_id=self.name,
                ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
                project_id=ctx.project_id,
                description=f"{len(result.get('conflicts', []))} conflict(s) detected",
                output_snapshot=result,
            )

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            "Conflicts detected" if has else "No conflicts",
            status="blocked" if has else "completed",
            event="conflict_detected" if has else "agent_action",
            requires_action=has,
            extra={"conflict": result, "report_id": cr.id},
        )
        return result
