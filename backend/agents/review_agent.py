"""ReviewAgent — CrewAI 'Senior Code Reviewer' → self-critique of the diff."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.github_service import get_github_service
from utils.prompt_templates import REVIEW_SYSTEM, get_prompt

_SCHEMA = {
    "findings": [
        {
            "severity": "LOW|MEDIUM|HIGH",
            "category": "plan_alignment|bug|security|missing_tests|hardcoded|style",
            "location": "string",
            "description": "string",
        }
    ],
    "highest_severity": "NONE|LOW|MEDIUM|HIGH",
    "summary": "string",
}


class ReviewAgent(BaseAgent):
    name = "ReviewAgent"
    phase = "review"
    mode = "execution"
    tool_used = "github_service.get_diff"

    async def run(self, ctx: AgentRunContext, plan: dict, build: dict) -> dict:
        branch = build.get("branch", "")
        await self.emit(ctx, "Reviewing generated code diff", status="in_progress")
        run = self.start_run(ctx, {"branch": branch})

        gh = get_github_service()
        diff = gh.get_diff(branch)
        system = await get_prompt("review_system", REVIEW_SYSTEM)

        import json

        user = (
            f"PLAN:\n{json.dumps(plan, default=str)[:3000]}\n\n"
            f"DIFF:\n{diff[:8000]}\n\n"
            f"TEST OUTPUT:\n{build.get('test_output', '')[:1500]}"
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
            session_id=ctx.session_id,
        )
        highest = str(result.get("highest_severity", "NONE")).upper()
        if highest not in {"NONE", "LOW", "MEDIUM", "HIGH"}:
            highest = "HIGH" if any(f.get("severity") == "HIGH" for f in result.get("findings", [])) else "NONE"
        result["highest_severity"] = highest

        ctx.scratch["review"] = result
        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            f"Review complete — highest severity {highest}",
            status="needs_review" if highest == "HIGH" else "completed",
            detail=result.get("summary", "")[:200],
        )
        return result
