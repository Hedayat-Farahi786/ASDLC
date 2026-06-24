"""DuplicateAgent — LangChain embeddings → semantic similarity vs existing tickets."""
from __future__ import annotations

from agents.base import AgentRunContext, BaseAgent
from config import settings
from models import AuditEventType, DuplicateCheck, RunStatus
from services.audit_service import audit_service
from services.embedding_service import get_embedding_service
from services.jira_service import get_jira_service


class DuplicateAgent(BaseAgent):
    name = "DuplicateAgent"
    phase = "duplicate"
    tool_used = "embedding_service.cosine"

    async def run(self, ctx: AgentRunContext, work_item_input: dict) -> dict:
        await self.emit(ctx, "Checking for semantic duplicates")
        run = self.start_run(ctx, {"input": work_item_input})

        emb = get_embedding_service()
        jira = get_jira_service()
        text = f"{work_item_input.get('title', '')}. {work_item_input.get('description', '')}"
        query_vec = emb.embed(text)

        existing = await jira.get_all_tickets()
        candidates = []
        for t in existing:
            cand_vec = emb.embed(f"{t['summary']}. {t['description']}")
            score = emb.cosine(query_vec, cand_vec)
            candidates.append({"key": t["key"], "summary": t["summary"], "similarity": round(score, 4), "status": t["status"]})
        candidates.sort(key=lambda c: c["similarity"], reverse=True)
        top = candidates[:5]
        max_sim = top[0]["similarity"] if top else 0.0

        if max_sim >= settings.DUPLICATE_BLOCK_THRESHOLD:
            action, event, status = "block", "duplicate_found", "blocked"
        elif max_sim >= settings.DUPLICATE_WARN_THRESHOLD:
            action, event, status = "warn", "duplicate_found", "needs_review"
        else:
            action, event, status = "pass", "agent_action", "completed"

        dc = DuplicateCheck(
            work_item_id=ctx.work_item.id if ctx.work_item else None,
            candidates_json=top,
            max_similarity=max_sim,
            action_taken=action,
        )
        ctx.db.add(dc)
        ctx.db.commit()

        if action != "pass":
            audit_service.record(
                ctx.db,
                event_type=AuditEventType.DUPLICATE_BLOCKED if action == "block" else AuditEventType.DUPLICATE_WARNED,
                actor_type="agent",
                actor_id=self.name,
                ticket_key=ctx.work_item.jira_key if ctx.work_item else None,
                project_id=ctx.project_id,
                description=f"Duplicate {action}: max similarity {max_sim:.2f}",
                output_snapshot={"candidates": top},
            )

        out = {"action": action, "max_similarity": max_sim, "candidates": top}
        self.finish_run(ctx, run, out, status=RunStatus.COMPLETED)
        await self.emit(
            ctx,
            f"Duplicate check: {action} (max {max_sim:.2f})",
            status=status,
            event=event,
            requires_action=action != "pass",
            extra={"duplicate": out},
        )
        return out
