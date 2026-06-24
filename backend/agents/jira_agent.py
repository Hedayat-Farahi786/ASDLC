"""JiraAgent — CrewAI 'Jira Project Manager' → Epic→Story→Task hierarchy."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from models import AuditEventType, RunStatus, WorkItem, WorkItemStatus, WorkItemType
from services.audit_service import audit_service
from services.jira_service import get_jira_service


class JiraAgent(BaseAgent):
    name = "JiraAgent"
    phase = "jira"
    mode = "kickoff"
    tool_used = "jira_service.create_issue"

    async def run(self, ctx: AgentRunContext, requirements: dict, estimated_stories: list[dict]) -> dict:
        await self.emit(ctx, "Creating Jira backlog (Epic → Story → Task)")
        run = self.start_run(ctx, {"story_count": len(estimated_stories)})
        jira = get_jira_service()

        project_name = (ctx.scratch.get("project_context", {}) or {}).get("project_name") or "ASDLC Project"
        epic = await jira.create_issue(
            summary=f"Epic: {project_name}",
            description=(requirements.get("prd", {}) or {}).get("problem_statement", project_name),
            issue_type="Epic",
            labels=["asdlc-generated", "kickoff"],
        )

        created = []
        for story in estimated_stories:
            ac = story.get("acceptance_criteria", [])
            desc = story.get("story", "") + "\n\nAcceptance Criteria:\n" + "\n".join(f"- {a}" for a in ac)
            issue = await jira.create_issue(
                summary=story.get("title", "Story"),
                description=desc,
                issue_type="Story",
                story_points=story.get("story_points"),
                labels=["asdlc-generated"],
                parent_key=epic["key"] if epic.get("key") else None,
            )
            # persist as a WorkItem so it is executable + traceable
            wi = WorkItem(
                project_id=ctx.project_id,
                type=WorkItemType.STORY.value,
                source_mode=1,
                title=story.get("title", "Story"),
                raw_input_json={"story": story.get("story"), "source_lines": story.get("source_lines", [])},
                enriched_json=story,
                jira_key=issue.get("key"),
                jira_url=issue.get("url"),
                status=WorkItemStatus.READY.value,
                story_points=story.get("story_points"),
                created_by="JiraAgent",
            )
            ctx.db.add(wi)
            ctx.db.commit()
            audit_service.record(
                ctx.db,
                event_type=AuditEventType.TICKET_CREATED,
                actor_type="agent",
                actor_id=self.name,
                ticket_key=issue.get("key"),
                project_id=ctx.project_id,
                description=f"Created story {issue.get('key')}: {story.get('title')}",
                output_snapshot=issue,
            )
            created.append({"key": issue.get("key"), "url": issue.get("url"), "title": story.get("title"), "work_item_id": wi.id})
            await self.emit(ctx, f"Created {issue.get('key')}", detail=story.get("title", ""), ticket=issue.get("key"))

        out = {"epic": epic, "stories": created, "count": len(created)}
        self.finish_run(ctx, run, out, status=RunStatus.COMPLETED)
        await self.emit(ctx, "Backlog created in Jira", status="completed", detail=f"Epic {epic.get('key')} + {len(created)} stories")
        return out
