"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useWebSocket } from "@/lib/ws";
import { Card, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import { AgentActivityFeed } from "@/components/AgentActivityFeed";
import { RISK_COLORS } from "@/lib/utils";

export default function Dashboard() {
  const [summary, setSummary] = useState<any>(null);
  const { events, connected } = useWebSocket();

  async function load() {
    try {
      setSummary(await api.summary());
    } catch {}
  }
  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Dashboard</h1>
          <p className="text-sm text-muted">Autonomous SDLC — trustworthy, traceable, human-supervised.</p>
        </div>
        <span className="text-xs text-muted">
          {connected ? "● live" : "○ reconnecting"}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[
          { label: "Total Items", value: summary?.total_items },
          { label: "In Review", value: summary?.in_review },
          { label: "Pending Gates", value: summary?.pending_gates },
          { label: "Statuses", value: summary ? Object.keys(summary.by_status || {}).length : undefined },
        ].map((s) => (
          <Card key={s.label}>
            <div className="text-xs text-muted">{s.label}</div>
            {summary ? (
              <div className="mt-1 text-2xl font-bold">{s.value ?? 0}</div>
            ) : (
              <Skeleton className="mt-2 h-7 w-12" />
            )}
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>By Risk</CardTitle></CardHeader>
          <div className="space-y-2">
            {summary
              ? Object.entries(summary.by_risk || {}).map(([k, v]: any) => (
                  <div key={k} className="flex items-center justify-between text-sm">
                    <span style={{ color: RISK_COLORS[k] || "#fff" }}>{k}</span>
                    <span className="text-muted">{v as any}</span>
                  </div>
                ))
              : [1, 2, 3].map((i) => <Skeleton key={i} />)}
            {summary && !Object.keys(summary.by_risk || {}).length && <div className="text-xs text-muted">No data</div>}
          </div>
        </Card>
        <Card>
          <CardHeader><CardTitle>By Type</CardTitle></CardHeader>
          <div className="space-y-2">
            {summary
              ? Object.entries(summary.by_type || {}).map(([k, v]: any) => (
                  <div key={k} className="flex items-center justify-between text-sm">
                    <span>{k}</span>
                    <span className="text-muted">{v as any}</span>
                  </div>
                ))
              : [1, 2, 3].map((i) => <Skeleton key={i} />)}
            {summary && !Object.keys(summary.by_type || {}).length && <div className="text-xs text-muted">No data</div>}
          </div>
        </Card>
        <Card>
          <CardHeader><CardTitle>Quick Start</CardTitle></CardHeader>
          <div className="flex flex-col gap-2 text-sm">
            <Link href="/kickoff" className="rounded-lg border border-border px-3 py-2 hover:bg-input">🚀 Mode 1 — Project Kickoff</Link>
            <Link href="/submit" className="rounded-lg border border-border px-3 py-2 hover:bg-input">✍️ Mode 2 — Submit Work Item</Link>
            <Link href="/review" className="rounded-lg border border-border px-3 py-2 hover:bg-input">✅ Review Queue</Link>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Live Agent Activity</CardTitle></CardHeader>
        <div className="max-h-[420px] overflow-auto">
          <AgentActivityFeed events={events} />
        </div>
      </Card>
    </div>
  );
}
