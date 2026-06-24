"""QAAgent — CrewAI 'QA Engineer' + OpenHands → test validation."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from config import settings
from models import RunStatus
from services.github_service import get_github_service
from services.openhands_service import get_openhands_service
from utils.prompt_templates import QA_SYSTEM, get_prompt

_SCHEMA = {
    "passed": "boolean",
    "tests_passed": "number",
    "tests_failed": "number",
    "coverage_percent": "number",
    "linting_ok": "boolean",
    "broken_imports": "boolean",
    "failures": ["string"],
    "remediation": "string",
}


class QAAgent(BaseAgent):
    name = "QAAgent"
    phase = "qa"
    mode = "execution"
    tool_used = "openhands_service.run_tests"

    async def run(self, ctx: AgentRunContext, build: dict) -> dict:
        branch = build.get("branch", "")
        await self.emit(ctx, "Validating tests, coverage and lint", status="in_progress")
        run = self.start_run(ctx, {"branch": branch})

        oh = get_openhands_service()
        gh = get_github_service()
        test_result = await oh.run_tests(branch)
        files = gh.get_commit_files(build.get("commits", [{}])[0].get("sha", "")) if build.get("commits") else []

        system = await get_prompt("qa_system", QA_SYSTEM)
        import json

        user = (
            f"TEST RUN RESULT:\n{json.dumps(test_result, default=str)[:4000]}\n\n"
            f"BUILD TEST OUTPUT:\n{build.get('test_output', '')[:2000]}\n\n"
            f"CHANGED FILES:\n{json.dumps(files)[:1000]}\n\n"
            f"Required minimum coverage: {settings.MIN_TEST_COVERAGE_PERCENT}%."
        )
        result = await self.llm.complete_structured(
            system_prompt=system,
            user_prompt=user,
            output_schema=_SCHEMA,
            agent_name=self.name,
            ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
            session_id=ctx.session_id,
        )
        coverage = int(result.get("coverage_percent", test_result.get("coverage", 0)) or 0)
        passed = bool(result.get("passed", test_result.get("passed", False))) and coverage >= settings.MIN_TEST_COVERAGE_PERCENT
        # In dry-run mode OpenHands cannot execute; treat as conditional pass so the
        # pipeline can proceed to a PR for human review rather than dead-ending.
        if build.get("dry_run"):
            passed = True
            result["note"] = "OpenHands dry-run — QA conditionally passed for human review."
        result["passed"] = passed
        result["coverage_percent"] = coverage

        ctx.scratch["qa"] = result
        self.finish_run(ctx, run, result, status=RunStatus.COMPLETED if passed else RunStatus.NEEDS_REVIEW)
        await self.emit(
            ctx,
            f"QA {'passed' if passed else 'failed'} ({coverage}% coverage)",
            status="completed" if passed else "needs_review",
            detail=result.get("remediation", "")[:200] if not passed else "",
        )
        return result
