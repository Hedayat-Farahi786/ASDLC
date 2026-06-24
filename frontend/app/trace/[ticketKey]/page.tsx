"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { Card, CardHeader, CardTitle, Button, Skeleton, Badge } from "@/components/ui";
import { StatusBadge, RiskBadge } from "@/components/StatusBadge";
import { TraceTimeline } from "@/components/TraceTimeline";
import { RollbackPanel } from "@/components/RollbackPanel";
import { TYPE_META } from "@/lib/utils";

export default function TracePage() {
  const { ticketKey } = useParams<{ ticketKey: string }>();
  const [chain, setChain] = useState<any>(null);

  useEffect(() => {
    async function load() {
      try { setChain(await api.trace(ticketKey)); } catch {}
    }
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [ticketKey]);

  if (!chain) return <Card><Skeleton className="h-64" /></Card>;
  if (!chain.found) return <Card><div className="text-muted">No trace found for {ticketKey}.</div></Card>;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-lg">{TYPE_META[chain.type]?.icon}</span>
          <h1 className="text-xl font-bold">{chain.ticket_key}</h1>
          <RiskBadge risk={chain.risk_level} />
          <StatusBadge status={chain.status} />
          <Badge color="#6366f1">{chain.source_mode === 1 ? "kickoff" : "ongoing"}</Badge>
        </div>
        <div className="flex gap-2">
          {chain.jira_url && <a href={chain.jira_url} target="_blank" rel="noreferrer"><Button variant="outline">Open in Jira</Button></a>}
          <a href={api.tracePdfUrl(ticketKey)} target="_blank" rel="noreferrer"><Button variant="outline">Export PDF</Button></a>
        </div>
      </div>
      <div className="text-sm text-muted">{chain.title}</div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>Traceability Timeline</CardTitle></CardHeader>
            <TraceTimeline timeline={chain.timeline} />
          </Card>

          {chain.redo_history?.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Redo History</CardTitle></CardHeader>
              <div className="space-y-1 text-sm">
                {chain.redo_history.map((r: any, i: number) => (
                  <div key={i} className="flex justify-between rounded bg-input px-2 py-1">
                    <span>{r.agent} · run #{r.run_number}</span>
                    <span className="text-muted">{r.feedback || r.status}</span>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Source</CardTitle></CardHeader>
            {chain.source?.mode === "kickoff" ? (
              <div className="space-y-1 text-xs">
                {(chain.source.transcript_lines || []).map((l: any, i: number) => (
                  <div key={i} className="rounded bg-input px-2 py-1">{typeof l === "string" ? l : l.text}</div>
                ))}
                {!(chain.source.transcript_lines || []).length && <div className="text-muted">Generated from uploaded knowledge.</div>}
              </div>
            ) : (
              <pre className="overflow-auto rounded bg-input p-2 text-xs">{JSON.stringify(chain.source?.form_submission, null, 2)}</pre>
            )}
          </Card>

          <Card>
            <CardHeader><CardTitle>Validation</CardTitle></CardHeader>
            {(chain.validation || []).map((v: any, i: number) => (
              <div key={i} className="mb-2 text-xs">
                <Badge color={v.recommended_action === "PROCEED" ? "#22c55e" : "#eab308"}>{v.recommended_action}</Badge>
                <span className="ml-2 text-muted">conf {Math.round((v.confidence || 0) * 100)}%</span>
                {(v.flags || []).map((f: any, j: number) => <div key={j} className="mt-1 text-muted">⚑ {f.flag} ({f.severity})</div>)}
              </div>
            ))}
            {!(chain.validation || []).length && <div className="text-xs text-muted">—</div>}
          </Card>

          {(chain.duplicate_checks || []).length > 0 && (
            <Card>
              <CardHeader><CardTitle>Duplicate Check</CardTitle></CardHeader>
              {chain.duplicate_checks.map((d: any, i: number) => (
                <div key={i} className="text-xs">
                  <div>max similarity {Math.round((d.max_similarity || 0) * 100)}% → {d.action}</div>
                  {(d.candidates || []).slice(0, 3).map((c: any, j: number) => (
                    <div key={j} className="text-muted">{c.key} · {Math.round(c.similarity * 100)}%</div>
                  ))}
                </div>
              ))}
            </Card>
          )}

          <Card>
            <CardHeader><CardTitle>Gates</CardTitle></CardHeader>
            {(chain.gates || []).map((g: any, i: number) => (
              <div key={i} className="mb-1 flex items-center justify-between text-xs">
                <span>{g.gate_type} gate</span>
                <StatusBadge status={g.status} />
              </div>
            ))}
            {!(chain.gates || []).length && <div className="text-xs text-muted">No gates required.</div>}
          </Card>

          <RollbackPanel workItemId={chain.internal_id} ticketKey={chain.ticket_key} />
        </div>
      </div>
    </div>
  );
}
