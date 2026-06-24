"""IntakeAgent — LangChain document loaders → structured ProjectContext."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.file_service import get_file_service
from utils.prompt_templates import INTAKE_SYSTEM, get_prompt

_SCHEMA = {
    "project_name": "string",
    "summary": "string",
    "goals": ["string"],
    "non_goals": ["string"],
    "constraints": ["string"],
    "stakeholders": ["string"],
    "tech_stack": {"frontend": "string", "backend": "string", "infra": "string"},
    "source_lines": [
        {"text": "exact source line", "topic": "what it informs"}
    ],
    "open_questions": ["string"],
    "confidence": "number 0..1",
}


class IntakeAgent(BaseAgent):
    name = "IntakeAgent"
    phase = "intake"
    mode = "kickoff"
    tool_used = "langchain.document_loaders"

    async def run(self, ctx: AgentRunContext, sources: list[dict]) -> dict:
        await self.emit(ctx, "Loading and parsing uploaded knowledge", status="in_progress")
        files = get_file_service()
        corpus = files.load_many(sources)
        run = self.start_run(ctx, {"source_count": len(sources), "chars": len(corpus)})

        chunks = files.split(corpus)
        system = await get_prompt("intake_system", INTAKE_SYSTEM)
        user = (
            "Extract a structured ProjectContext from the following raw project "
            "knowledge. Preserve exact source lines for each goal so the result is "
            f"fully traceable.\n\n{corpus[:18000]}"
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            session_id=ctx.session_id,
        )
        result.setdefault("chunk_count", len(chunks))
        ctx.scratch["project_context"] = result

        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            "ProjectContext extracted",
            status="completed",
            detail=f"{len(result.get('goals', []))} goals, {len(chunks)} chunks",
        )
        return result
