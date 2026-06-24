"""RollbackAgent — CrewAI → reverse all artifacts for a work item / project.

Thin agent wrapper over :mod:`services.rollback_service` that adds LLM-authored
human-readable summaries and emits WebSocket progress.
"""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.rollback_service import rollback_service
from utils.prompt_templates import ROLLBACK_SYSTEM, get_prompt


class RollbackAgent(BaseAgent):
    name = "RollbackAgent"
    phase = "rollback"
    mode = "execution"
    tool_used = "rollback_service"

    async def run(self, ctx: AgentRunContext, level: str, reason: str, actor: str) -> dict:
        await self.emit(ctx, f"Starting {level} rollback", status="in_progress", event="rollback_started")
        run = self.start_run(ctx, {"level": level, "reason": reason})

        if level == "pr":
            result = await rollback_service.rollback_pr(ctx.db, ctx.work_item.id, reason, actor)
        elif level == "ticket":
            result = await rollback_service.rollback_ticket(ctx.db, ctx.work_item.id, reason, actor)
        else:
            result = await rollback_service.rollback_project(ctx.db, ctx.project_id, reason, actor)

        system = await get_prompt("rollback_system", ROLLBACK_SYSTEM)
        import json

        summary = await self.llm.complete(
            system_prompt=system,
            user_prompt=f"Summarise these executed rollback steps for an audit log:\n{json.dumps(result.get('actions', []), default=str)[:3000]}",
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        result["summary"] = summary.text
        result["_llm_meta"] = summary.as_meta()

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            f"{level.title()} rollback complete",
            status="completed",
            event="rollback_complete",
            detail=f"{len(result.get('actions', []))} steps",
        )
        return result
