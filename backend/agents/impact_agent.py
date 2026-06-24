"""ImpactAgent — CrewAI 'Senior Engineer' + GitHub file tree → risk + points."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.github_service import get_github_service
from utils.prompt_templates import IMPACT_SYSTEM, get_prompt

_FIB = {1, 2, 3, 5, 8, 13}
_RISK = {"low", "medium", "high", "critical"}

_SCHEMA = {
    "affected_files": ["string"],
    "risk_level": "low|medium|high|critical",
    "story_points": "one of 1,2,3,5,8,13",
    "critical_triggers": ["string"],
    "reasoning": "string",
}


class ImpactAgent(BaseAgent):
    name = "ImpactAgent"
    phase = "impact"
    tool_used = "github_service.get_file_tree"

    async def run(self, ctx: AgentRunContext, enriched: dict) -> dict:
        await self.emit(ctx, "Assessing impact, risk and effort")
        run = self.start_run(ctx, {"enriched": enriched})

        gh = get_github_service()
        tree = gh.get_file_tree()
        system = await get_prompt("impact_system", IMPACT_SYSTEM)
        import json

        user = (
            f"WORK ITEM:\n{json.dumps(enriched)[:3000]}\n\n"
            f"REPOSITORY FILE TREE (sample):\n{json.dumps(tree[:300])[:5000]}\n\n"
            "Escalate to Critical for auth/payments/security, DB migrations, CI/CD config, "
            ">20 files, or 13 points."
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )

        risk = str(result.get("risk_level", "low")).lower()
        if risk not in _RISK:
            risk = "low"
        sp = _snap(result.get("story_points"))
        # deterministic critical escalation rules
        affected = result.get("affected_files", []) or []
        text = json.dumps(enriched).lower()
        triggers = list(result.get("critical_triggers", []) or [])
        if any(k in text for k in ("auth", "payment", "security", "migration", "ci/cd", "pipeline")):
            triggers.append("sensitive-domain")
        if len(affected) > 20:
            triggers.append(">20 files")
        if sp == 13:
            triggers.append("13 story points")
        if triggers:
            risk = "critical"
        result["risk_level"] = risk
        result["story_points"] = sp
        result["critical_triggers"] = sorted(set(triggers))

        ctx.scratch["impact"] = result
        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            f"Risk: {risk}, {sp} points",
            status="completed",
            risk_level=risk,
            detail=f"{len(affected)} files affected",
        )
        return result


def _snap(value) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        return 3
    return v if v in _FIB else min(_FIB, key=lambda f: abs(f - v))
