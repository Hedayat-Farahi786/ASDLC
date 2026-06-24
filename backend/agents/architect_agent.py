"""ArchitectAgent — MetaGPT Architect → system design + mermaid + data models."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from agents.metagpt_bridge import run_role
from models import RunStatus
from utils.prompt_templates import ARCHITECT_SYSTEM, get_prompt

_SCHEMA = {
    "system_design": "string (prose overview)",
    "components": [{"name": "string", "responsibility": "string"}],
    "mermaid_diagram": "string (valid mermaid 'graph TD' source)",
    "data_models": [
        {
            "entity": "string",
            "fields": [{"name": "string", "type": "string"}],
            "relationships": ["string"],
        }
    ],
    "api_endpoints": [
        {"method": "GET|POST|PUT|DELETE", "path": "string", "description": "string"}
    ],
    "tech_stack": [{"layer": "string", "choice": "string", "rationale": "string"}],
    "decisions": [{"decision": "string", "rationale": "string"}],
}


class ArchitectAgent(BaseAgent):
    name = "ArchitectAgent"
    phase = "architecture"
    mode = "kickoff"
    tool_used = "metagpt.Architect"

    async def run(self, ctx: AgentRunContext, requirements: dict) -> dict:
        await self.emit(ctx, "Designing system architecture (MetaGPT Architect)")
        run = self.start_run(ctx, {"feature_count": len(requirements.get("features", []))})

        system = await get_prompt("architect_system", ARCHITECT_SYSTEM)
        instruction = (
            "Design the system for this PRD. Provide components, a valid Mermaid "
            "component diagram, data models, REST API endpoints, a tech-stack "
            "recommendation with rationale, and key architecture decisions.\n\n"
            f"{_compact(requirements)}"
        )
        result = await run_role(
            "Architect",
            instruction,
            llm=self.llm,
            output_schema=_SCHEMA,
            agent_name=self.name,
            system_prompt=system,
            session_id=ctx.session_id,
        )
        if not result.get("mermaid_diagram"):
            result["mermaid_diagram"] = _fallback_mermaid(result)
        ctx.scratch["architecture"] = result

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            "System design complete",
            status="completed",
            detail=f"{len(result.get('components', []))} components, {len(result.get('api_endpoints', []))} endpoints",
        )
        return result


def _compact(req: dict) -> str:
    import json

    return json.dumps(
        {"prd": req.get("prd"), "features": req.get("features", [])[:20]}, default=str
    )[:6000]


def _fallback_mermaid(result: dict) -> str:
    nodes = result.get("components", [])[:8]
    lines = ["graph TD"]
    prev = "Client[Client]"
    lines.append("  Client[Client] --> API[API Gateway]")
    for i, c in enumerate(nodes):
        nid = f"C{i}"
        label = c.get("name", f"Component{i}").replace(" ", "_")
        lines.append(f"  API --> {nid}[{label}]")
    lines.append("  API --> DB[(Database)]")
    return "\n".join(lines)
