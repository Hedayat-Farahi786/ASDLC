"use client";
import { AgentEvent } from "@/lib/ws";
import { timeAgo } from "@/lib/utils";

const MODE_TONE: Record<string, string> = {
  kickoff: "#6366f1",
  ongoing: "#f59e0b",
  execution: "#14b8a6",
};

export function AgentActivityFeed({ events }: { events: AgentEvent[] }) {
  if (!events.length) {
    return <div className="text-sm text-muted">No agent activity yet. Submit a work item or run a kickoff.</div>;
  }
  return (
    <div className="flex flex-col gap-2">
      {events.map((e, i) => {
        const tone = MODE_TONE[e.mode || ""] || "#6366f1";
        const isAlert = e.event === "critical_alert" || e.status === "failed";
        return (
          <div
            key={i}
            className="rounded-lg border border-border bg-input/40 px-3 py-2"
            style={{ borderLeft: `3px solid ${isAlert ? "#ef4444" : tone}` }}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm">
                <span className="font-semibold text-white">{e.agent || "Agent"}</span>
                {e.ticket && <span className="text-accent">{e.ticket}</span>}
                <span className="text-muted">{e.action}</span>
              </div>
              <span className="text-xs text-muted">{timeAgo(e.timestamp)}</span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
              {e.tool_used && <span className="rounded bg-input px-1.5 py-0.5 font-mono">{e.tool_used}</span>}
              {e.status && <span>· {e.status}</span>}
              {e.llm_provider && <span>· {e.llm_provider}/{e.llm_model}</span>}
              {e.detail && <span className="text-muted">— {e.detail}</span>}
              {e.requires_action && e.action_url && (
                <a href={e.action_url} className="text-accent underline">action needed →</a>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
