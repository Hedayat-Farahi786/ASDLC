"""RequirementsAgent — MetaGPT ProductManager → PRD + user stories."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from agents.metagpt_bridge import run_role
from models import RunStatus
from utils.prompt_templates import REQUIREMENTS_SYSTEM, get_prompt

_SCHEMA = {
    "prd": {
        "problem_statement": "string",
        "goals": ["string"],
        "non_goals": ["string"],
        "success_metrics": ["string"],
    },
    "personas": [{"name": "string", "needs": "string", "pain_points": "string"}],
    "features": [
        {"name": "string", "priority": "Must|Should|Could|Wont", "description": "string"}
    ],
    "user_stories": [
        {
            "title": "string",
            "story": "As a <role>, I want <capability>, so that <benefit>",
            "acceptance_criteria": ["string"],
            "feature": "string",
        }
    ],
    "competitive_analysis": "string (optional, may be empty)",
}


class RequirementsAgent(BaseAgent):
    name = "RequirementsAgent"
    phase = "requirements"
    mode = "kickoff"
    tool_used = "metagpt.ProductManager"

    async def run(self, ctx: AgentRunContext, project_context: dict) -> dict:
        await self.emit(ctx, "Generating PRD and user stories (MetaGPT ProductManager)")
        run = self.start_run(ctx, {"project_context_summary": project_context.get("summary", "")})

        system = await get_prompt("requirements_system", REQUIREMENTS_SYSTEM)
        instruction = (
            "Produce a complete PRD with personas, a prioritised feature list (MoSCoW), "
            "and detailed user stories with testable acceptance criteria, based on this "
            f"ProjectContext:\n\n{_compact(project_context)}"
        )
        result = await run_role(
            "ProductManager",
            instruction,
            llm=self.llm,
            output_schema=_SCHEMA,
            agent_name=self.name,
            system_prompt=system,
            session_id=ctx.session_id,
        )
        ctx.scratch["requirements"] = result

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            "PRD + stories generated",
            status="completed",
            detail=f"{len(result.get('user_stories', []))} user stories, engine={result.get('_engine')}",
        )
        return result


def _compact(ctx: dict) -> str:
    import json

    keep = {k: ctx.get(k) for k in ("project_name", "summary", "goals", "non_goals", "constraints", "tech_stack")}
    return json.dumps(keep, default=str)[:6000]
