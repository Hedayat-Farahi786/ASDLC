"""StoryPointAgent — CrewAI 'Senior Engineering Lead' → Fibonacci estimates."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from utils.prompt_templates import STORY_POINT_SYSTEM, get_prompt

_FIB = {1, 2, 3, 5, 8, 13}

_SCHEMA = {
    "estimates": [
        {"title": "string", "story_points": "one of 1,2,3,5,8,13", "rationale": "string"}
    ]
}


class StoryPointAgent(BaseAgent):
    name = "StoryPointAgent"
    phase = "estimation"
    mode = "kickoff"
    tool_used = "crewai.SeniorEngineeringLead"

    async def run(self, ctx: AgentRunContext, user_stories: list[dict]) -> dict:
        await self.emit(ctx, "Estimating story points (Fibonacci)")
        run = self.start_run(ctx, {"story_count": len(user_stories)})

        system = await get_prompt("story_point_system", STORY_POINT_SYSTEM)
        titles = [{"title": s.get("title", ""), "story": s.get("story", "")} for s in user_stories]
        import json

        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt="Estimate Fibonacci story points for each story:\n" + json.dumps(titles)[:8000],
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        # snap to nearest fibonacci + merge back onto stories
        est_by_title = {}
        for e in result.get("estimates", []):
            sp = _snap(e.get("story_points"))
            e["story_points"] = sp
            est_by_title[e.get("title", "")] = e
        merged = []
        for s in user_stories:
            e = est_by_title.get(s.get("title", ""), {"story_points": 3, "rationale": "default estimate"})
            merged.append({**s, "story_points": e["story_points"], "estimate_rationale": e.get("rationale", "")})
        out = {"stories": merged, "estimates": result.get("estimates", []), "_llm_meta": result.get("_llm_meta", {})}
        ctx.scratch["estimated_stories"] = merged

        self.finish_run(ctx, run, out, status=RunStatus.COMPLETED)
        await self.emit(ctx, "Estimates complete", status="completed", detail=f"{len(merged)} stories estimated")
        return out


def _snap(value) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        return 3
    if v in _FIB:
        return v
    return min(_FIB, key=lambda f: abs(f - v))
