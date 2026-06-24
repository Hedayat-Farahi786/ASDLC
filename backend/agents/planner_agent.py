"""PlannerAgent — MetaGPT ProjectManager → implementation plan."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from agents.metagpt_bridge import run_role
from models import RunStatus
from services.jira_service import get_jira_service
from services.knowledge_service import knowledge_service
from utils.prompt_templates import PLANNER_SYSTEM, get_prompt

_SCHEMA = {
    "summary": "string",
    "steps": [{"order": "number", "description": "string"}],
    "files": [{"path": "string", "action": "create|modify|delete", "intent": "string"}],
    "test_cases": [{"name": "string", "asserts": "string"}],
    "edge_cases": ["string"],
    "risk_notes": ["string"],
    "dependency_order": ["string"],
}


class PlannerAgent(BaseAgent):
    name = "PlannerAgent"
    phase = "planning"
    mode = "execution"
    tool_used = "metagpt.ProjectManager"

    async def run(self, ctx: AgentRunContext, feedback: str | None = None) -> dict:
        await self.emit(ctx, "Creating implementation plan (MetaGPT ProjectManager)", status="in_progress")
        run = self.start_run(ctx, {"feedback": feedback})

        ticket_key = ctx.work_item.jira_key if ctx.work_item else None
        ticket = {}
        if ticket_key:
            try:
                ticket = await get_jira_service().get_issue(ticket_key)
            except Exception:
                ticket = {}
        context = knowledge_service.get_context(ctx.db, ctx.project_id) if ctx.project_id else {}
        system = await get_prompt("planner_system", PLANNER_SYSTEM)

        import json

        instruction = (
            f"TICKET:\n{json.dumps(ctx.work_item.enriched_json if ctx.work_item else {}, default=str)[:3000]}\n\n"
            f"JIRA DETAIL:\n{json.dumps(ticket, default=str)[:1500]}\n\n"
            f"ARCHITECTURE CONTEXT:\n{json.dumps(context.get('architecture', {}), default=str)[:2500]}\n\n"
            + (f"REVISION FEEDBACK (address this):\n{feedback}\n" if feedback else "")
            + "Produce a precise, executable implementation plan."
        )
        result = await run_role(
            "ProjectManager",
            instruction,
            llm=self.llm,
            output_schema=_SCHEMA,
            agent_name=self.name,
            system_prompt=system,
            ticket_key=ticket_key,
            session_id=ctx.session_id,
        )
        ctx.scratch["plan"] = result
        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            "Implementation plan ready",
            status="completed",
            detail=f"{len(result.get('files', []))} files, {len(result.get('test_cases', []))} tests",
        )
        return result
