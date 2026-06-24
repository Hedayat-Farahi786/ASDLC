"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useWebSocket } from "@/lib/ws";
import { Card, CardHeader, CardTitle } from "@/components/ui";
import { AgentActivityFeed } from "@/components/AgentActivityFeed";

const PHASES = [
  { key: "kickoff", label: "Kickoff", tone: "#6366f1", agents: ["IntakeAgent", "RequirementsAgent", "ArchitectAgent", "StoryPointAgent", "JiraAgent"] },
  { key: "ongoing", label: "Mode 2 Intake", tone: "#f59e0b", agents: ["ValidationAgent", "DuplicateAgent", "ConflictAgent", "TriageAgent", "ImpactAgent", "TicketAgent"] },
  { key: "execution", label: "Execution", tone: "#14b8a6", agents: ["PlannerAgent", "BuilderAgent", "ReviewAgent", "QAAgent", "PRAgent"] },
];

export default function PipelinePage() {
  const { events, connected } = useWebSocket();
  const [active, setActive] = useState<any[]>([]);

  useEffect(() => {
    async function load() {
      try {
        const r = await api.activeRuns();
        setActive(r.active || []);
      } catch {}
    }
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  function lastFor(agent: string) {
    return events.find((e) => e.agent === agent);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Live Pipeline</h1>
        <span className="text-xs text-muted">{connected ? "● live" : "○ reconnecting"} · {active.length} active</span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {PHASES.map((p) => (
          <Card key={p.key} style={{ borderTop: `3px solid ${p.tone}` }}>
            <CardHeader><CardTitle>{p.label}</CardTitle></CardHeader>
            <div className="space-y-2">
              {p.agents.map((a) => {
                const e = lastFor(a);
                return (
                  <div key={a} className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm">
                    <span>{a}</span>
                    <span className="text-xs text-muted">{e?.status || "idle"}</span>
                  </div>
                );
              })}
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Event Stream</CardTitle></CardHeader>
        <div className="max-h-[460px] overflow-auto">
          <AgentActivityFeed events={events} />
        </div>
      </Card>
    </div>
  );
}
