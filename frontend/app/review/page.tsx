"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Card, Button, Textarea, Tabs, Skeleton } from "@/components/ui";
import { RiskBadge } from "@/components/StatusBadge";
import { TYPE_META, timeAgo } from "@/lib/utils";

export default function ReviewPage() {
  const [queue, setQueue] = useState<any>(null);
  const [tab, setTab] = useState("plan");

  async function load() {
    setQueue(await api.reviewQueue());
  }
  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const list = queue?.[tab] || [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Review Queue</h1>
      {!queue ? (
        <Card><Skeleton className="h-32" /></Card>
      ) : (
        <>
          <Tabs
            active={tab}
            onChange={setTab}
            tabs={[
              { key: "plan", label: "Plan Review", count: queue.plan?.length },
              { key: "code", label: "Code Review", count: queue.code?.length },
              { key: "pr", label: "PR Approval", count: queue.pr?.length },
              { key: "escalated", label: "Escalated", count: queue.escalated?.length },
            ]}
          />
          <div className="space-y-4">
            {list.map((g: any) => <GateCard key={g.gate_id} gate={g} tab={tab} onDone={load} />)}
            {!list.length && <Card><div className="text-sm text-muted">Nothing in this queue.</div></Card>}
          </div>
        </>
      )}
    </div>
  );
}

function GateCard({ gate, tab, onDone }: any) {
  const [feedback, setFeedback] = useState("");
  const [diff, setDiff] = useState<string>("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (tab === "code") api.reviewDiff(gate.work_item_id).then((r) => setDiff(r.diff || "")).catch(() => {});
  }, [tab, gate.work_item_id]);

  async function decide(approved: boolean) {
    if (!approved && !feedback.trim()) {
      alert("Feedback is required when requesting changes / rejecting.");
      return;
    }
    setBusy(true);
    try {
      await api.decideGate({ gate_id: gate.gate_id, approved, reviewer_id: "reviewer", feedback });
      onDone();
    } finally {
      setBusy(false);
    }
  }

  const plan = gate.content?.plan;
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-lg">{TYPE_META[gate.type]?.icon}</span>
          <Link href={`/trace/${gate.ticket_key}`} className="font-mono text-accent">{gate.ticket_key || gate.work_item_id.slice(0, 8)}</Link>
          <span className="text-sm text-white">{gate.title}</span>
          <RiskBadge risk={gate.risk_level} />
          <span className="rounded bg-input px-2 py-0.5 text-xs">{gate.gate_type} gate</span>
        </div>
        <span className="text-xs text-muted">
          {timeAgo(gate.created_at)}
          {gate.countdown_seconds != null && gate.countdown_seconds > 0 && (
            <span className="ml-2 text-risk-medium">⏳ {Math.floor(gate.countdown_seconds / 3600)}h left</span>
          )}
        </span>
      </div>

      {gate.gate_type === "plan" && plan && (
        <div className="mb-3 rounded-lg bg-input p-3 text-sm">
          <div className="font-semibold">{plan.summary}</div>
          <div className="mt-2 text-xs text-muted">Files:</div>
          <ul className="ml-4 list-disc text-xs">
            {(plan.files || []).map((f: any, i: number) => <li key={i}>{f.action} <span className="font-mono">{f.path}</span> — {f.intent}</li>)}
          </ul>
          <div className="mt-2 text-xs text-muted">Tests: {(plan.test_cases || []).map((t: any) => t.name).join(", ") || "—"}</div>
        </div>
      )}

      {tab === "code" && (
        <pre className="mb-3 max-h-64 overflow-auto rounded-lg bg-input p-3 text-xs">{diff || "Loading diff…"}</pre>
      )}

      {gate.gate_type === "pr" && (
        <div className="mb-3 rounded-lg bg-input p-3 text-xs text-muted">
          QA: {JSON.stringify(gate.content?.qa?.coverage_percent)}% coverage · Review: {gate.content?.review?.highest_severity}
        </div>
      )}

      <Textarea rows={2} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="Feedback (required to request changes / reject)" className="mb-2" />
      <div className="flex gap-2">
        <Button variant="success" disabled={busy} onClick={() => decide(true)}>Approve</Button>
        <Button variant="amber" disabled={busy} onClick={() => decide(false)}>Request Changes</Button>
        <Button variant="danger" disabled={busy} onClick={() => decide(false)}>Reject</Button>
      </div>
    </Card>
  );
}
