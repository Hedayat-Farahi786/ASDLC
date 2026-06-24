"""TriageAgent — CrewAI 'Product Manager' → classify + enrich + prioritise."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.knowledge_service import knowledge_service
from utils.prompt_templates import TRIAGE_SYSTEM, get_prompt

_SCHEMA = {
    "type": "bug|feature|change|refactor|chore",
    "priority": "Highest|High|Medium|Low",
    "title": "string",
    "description": "string",
    "acceptance_criteria": ["string"],
    "root_cause_hypothesis": "string (bugs only, else empty)",
    "labels": ["string"],
    "reasoning": "string",
}


class TriageAgent(BaseAgent):
    name = "TriageAgent"
    phase = "triage"
    tool_used = "knowledge_service.get_context"

    async def run(self, ctx: AgentRunContext, work_item_input: dict) -> dict:
        await self.emit(ctx, "Classifying and enriching the work item")
        run = self.start_run(ctx, {"input": work_item_input})

        context = knowledge_service.get_context(ctx.db, ctx.project_id) if ctx.project_id else {}
        system = await get_prompt("triage_system", TRIAGE_SYSTEM)
        import json

        user = (
            f"WORK ITEM:\n{json.dumps(work_item_input)[:4000]}\n\n"
            f"PROJECT CONTEXT:\n{json.dumps(context, default=str)[:4000]}"
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        ctx.scratch["enriched"] = result
        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            f"Triaged as {result.get('type')} ({result.get('priority')})",
            status="completed",
            detail=result.get("title", ""),
        )
        return result
