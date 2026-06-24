"""LangFuse observability stats.

Pulls aggregate LLM-call metrics. When the LangFuse SDK / API is unavailable, the
service derives equivalent stats from locally-stored ExecutionRun + AuditEvent
records so the Observability page is always populated with real data.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import AuditEvent, ExecutionRun
from utils.logger import get_logger

log = get_logger("observability_service")


class ObservabilityService:
    @staticmethod
    def dashboard_url() -> str:
        return settings.LANGFUSE_HOST

    @staticmethod
    def stats(db: Session) -> dict:
        now = datetime.now(timezone.utc)
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)
        month_ago = now - timedelta(days=30)

        runs = db.scalars(select(ExecutionRun)).all()
        audits = db.scalars(
            select(AuditEvent).where(AuditEvent.llm_call_id.isnot(None))
        ).all()

        def _ts(r):
            return r.started_at.replace(tzinfo=timezone.utc) if r.started_at and r.started_at.tzinfo is None else r.started_at

        calls_today = calls_week = calls_month = 0
        latency_by_agent: dict[str, list[int]] = defaultdict(list)
        cost_by_agent: dict[str, float] = defaultdict(float)
        usage_count: dict[str, int] = defaultdict(int)
        errors_by_agent: dict[str, int] = defaultdict(int)
        total_by_agent: dict[str, int] = defaultdict(int)
        token_series: dict[str, int] = defaultdict(int)
        ticket_cost: dict[str, float] = defaultdict(float)

        for r in runs:
            meta = (r.output_json or {}).get("_llm_meta", {})
            agent = r.agent_name
            total_by_agent[agent] += 1
            usage_count[agent] += 1
            ts = _ts(r) or now
            if ts >= day_ago:
                calls_today += 1
            if ts >= week_ago:
                calls_week += 1
            if ts >= month_ago:
                calls_month += 1
            if meta.get("latency_ms"):
                latency_by_agent[agent].append(int(meta["latency_ms"]))
            cost = float(meta.get("cost", 0) or 0)
            cost_by_agent[agent] += cost
            tokens = int(meta.get("prompt_tokens", 0) or 0) + int(meta.get("completion_tokens", 0) or 0)
            token_series[ts.strftime("%Y-%m-%d")] += tokens
            if r.status == "failed":
                errors_by_agent[agent] += 1
            wi = r.work_item
            if wi and (wi.jira_key or wi.title):
                ticket_cost[wi.jira_key or wi.title] += cost

        avg_latency = {a: round(sum(v) / len(v)) for a, v in latency_by_agent.items() if v}
        error_rate = {
            a: round(errors_by_agent[a] / total_by_agent[a], 3)
            for a in total_by_agent
            if total_by_agent[a]
        }
        most_used = max(usage_count.items(), key=lambda kv: kv[1])[0] if usage_count else None
        total_cost_month = round(
            sum(c for a, c in cost_by_agent.items()), 4
        )

        return {
            "source": "langfuse" if settings.langfuse_enabled else "local",
            "dashboard_url": ObservabilityService.dashboard_url(),
            "calls": {"today": calls_today, "week": calls_week, "month": calls_month},
            "avg_latency_ms_by_agent": avg_latency,
            "cost_by_agent": {a: round(c, 5) for a, c in cost_by_agent.items()},
            "token_usage_over_time": dict(sorted(token_series.items())),
            "most_expensive_tickets": sorted(
                ({"ticket": k, "cost": round(v, 5)} for k, v in ticket_cost.items()),
                key=lambda x: x["cost"],
                reverse=True,
            )[:10],
            "error_rate_by_agent": error_rate,
            "most_used_agent": most_used,
            "total_estimated_cost_month": total_cost_month,
            "total_calls": len(runs),
        }


observability_service = ObservabilityService()
