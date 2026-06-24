"""TicketAgent — CrewAI 'Jira Administrator' → single enriched Jira ticket."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import AuditEventType, RunStatus, WorkItemStatus
from services.audit_service import audit_service
from services.jira_service import get_jira_service


class TicketAgent(BaseAgent):
    name = "TicketAgent"
    phase = "ticket"
    tool_used = "jira_service.create_issue"

    async def run(self, ctx: AgentRunContext, enriched: dict, impact: dict) -> dict:
        await self.emit(ctx, "Creating enriched Jira ticket")
        run = self.start_run(ctx, {"enriched": enriched, "impact": impact})
        jira = get_jira_service()

        ac = enriched.get("acceptance_criteria", [])
        description = (
            f"{enriched.get('description', '')}\n\n"
            f"Acceptance Criteria:\n" + "\n".join(f"- {a}" for a in ac) + "\n\n"
            f"Root Cause Hypothesis: {enriched.get('root_cause_hypothesis', 'n/a')}\n"
            f"Risk: {impact.get('risk_level')}\n"
            f"Affected files: {', '.join(impact.get('affected_files', [])[:15])}"
        )
        type_map = {"bug": "Bug", "feature": "Story", "change": "Task", "refactor": "Task", "chore": "Task"}
        issue = await jira.create_issue(
            summary=enriched.get("title", "Work Item"),
            description=description,
            issue_type=type_map.get(enriched.get("type", "feature"), "Task"),
            story_points=impact.get("story_points"),
            labels=["asdlc-generated"] + enriched.get("labels", []),
            priority=enriched.get("priority"),
        )

        if ctx.work_item:
            ctx.work_item.jira_key = issue.get("key")
            ctx.work_item.jira_url = issue.get("url")
            ctx.work_item.title = enriched.get("title", ctx.work_item.title)
            ctx.work_item.type = enriched.get("type", ctx.work_item.type)
            ctx.work_item.risk_level = impact.get("risk_level", "low")
            ctx.work_item.story_points = impact.get("story_points")
            ctx.work_item.enriched_json = enriched
            ctx.work_item.status = WorkItemStatus.READY.value
            ctx.db.commit()

        audit_service.record(
            ctx.db,
            event_type=AuditEventType.TICKET_CREATED,
            actor_type="agent",
            actor_id=self.name,
            ticket_key=issue.get("key"),
            project_id=ctx.project_id,
            description=f"Created ticket {issue.get('key')}: {enriched.get('title')}",
            output_snapshot=issue,
        )

        out = {"key": issue.get("key"), "url": issue.get("url"), "shadow": issue.get("shadow", False)}
        self.finish_run(ctx, run, out, status=RunStatus.COMPLETED)
        await self.emit(ctx, f"Ticket {issue.get('key')} created", status="completed", ticket=issue.get("key"))
        return out
