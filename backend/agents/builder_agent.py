"""BuilderAgent — OpenHands → code + tests + commits on a fresh branch."""
from __future__ import annotations

import re

from agents.base import AgentRunContext, BaseAgent
from models import RunStatus
from services.github_service import get_github_service
from services.openhands_service import get_openhands_service


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "task").lower()).strip("-")
    return s[:40] or "task"


class BuilderAgent(BaseAgent):
    name = "BuilderAgent"
    phase = "building"
    mode = "execution"
    tool_used = "openhands_service.run_task"

    async def run(self, ctx: AgentRunContext, plan: dict, feedback: str | None = None) -> dict:
        ticket_key = ctx.work_item.jira_key if ctx.work_item else "TASK"
        branch = f"asdlc/{(ticket_key or 'task').lower()}-{_slug(ctx.work_item.title if ctx.work_item else 'task')}"
        await self.emit(ctx, f"Building on branch {branch}", status="in_progress")
        run = self.start_run(ctx, {"plan": plan, "branch": branch, "feedback": feedback})

        gh = get_github_service()
        oh = get_openhands_service()
        branch_res = gh.create_branch(branch)

        import json

        instruction = (
            f"You are implementing Jira ticket {ticket_key} on branch '{branch}'.\n\n"
            f"IMPLEMENTATION PLAN:\n{json.dumps(plan, default=str)[:6000]}\n\n"
            + (f"ADDRESS THIS REVIEW FEEDBACK:\n{feedback}\n\n" if feedback else "")
            + "Write the code and the tests described in the plan, run the test suite, "
            "fix any failures, and commit your work with a clear message. Report the "
            "commits, the files changed, and the full test output."
        )
        oh_result = await oh.run_task(instruction, branch, ticket_key=ticket_key)

        out = {
            "branch": branch,
            "branch_created": branch_res.get("created", False),
            "commits": oh_result.get("commits", []),
            "files_changed": oh_result.get("files_changed", []),
            "test_output": oh_result.get("test_output", ""),
            "openhands_conversation": oh_result.get("conversation_id"),
            "dry_run": oh_result.get("dry_run", False),
            "ok": oh_result.get("ok", False),
            "tool_used": self.tool_used,
        }
        status = RunStatus.COMPLETED if out["ok"] else RunStatus.NEEDS_REVIEW
        ctx.scratch["build"] = out
        self.finish_run(ctx, run, out, status=status)

        if oh_result.get("timeout"):
            await self.emit(
                ctx, "OpenHands timed out — needs human review", status="needs_review",
                event="critical_alert", requires_action=True, action_url=f"/review?ticket={ticket_key}",
            )
        else:
            await self.emit(
                ctx,
                f"Build complete on {branch}",
                status="completed" if out["ok"] else "needs_review",
                detail=f"{len(out['commits'])} commit(s), {len(out['files_changed'])} file(s)",
            )
        return out
