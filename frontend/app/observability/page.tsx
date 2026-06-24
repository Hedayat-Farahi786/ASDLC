"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button, Card, Skeleton } from "@/components/ui";
import { ObservabilityStats } from "@/components/ObservabilityStats";

export default function ObservabilityPage() {
  const [stats, setStats] = useState<any>(null);

  useEffect(() => {
    async function load() {
      try {
        setStats(await api.obsStats());
      } catch {}
    }
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Observability</h1>
          <p className="text-sm text-muted">
            LLM traces, latency and cost. Source: <span className="text-accent">{stats?.source || "…"}</span>
          </p>
        </div>
        <a href={stats?.dashboard_url || "https://cloud.langfuse.com"} target="_blank" rel="noreferrer">
          <Button variant="outline">Open Full LangFuse Dashboard →</Button>
        </a>
      </div>
      {!stats ? <Card><Skeleton className="h-64" /></Card> : <ObservabilityStats stats={stats} />}
    </div>
  );
}
