"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useWebSocket } from "@/lib/ws";
import { Card, CardHeader, CardTitle, Button, Input, Textarea, Select } from "@/components/ui";
import { TYPE_META } from "@/lib/utils";
import { AgentActivityFeed } from "@/components/AgentActivityFeed";

const TYPES = ["bug", "feature", "change", "refactor", "chore"];

export default function SubmitPage() {
  const [type, setType] = useState("feature");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [repro, setRepro] = useState("");
  const [priority, setPriority] = useState("Medium");
  const [workItemId, setWorkItemId] = useState<string | null>(null);
  const [item, setItem] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [clarAnswers, setClarAnswers] = useState<Record<string, string>>({});
  const { events } = useWebSocket();
  const poll = useRef<any>(null);

  async function submit() {
    setBusy(true);
    setItem(null);
    try {
      const res = await api.submit({ type, title, description, reproduction_steps: repro, priority, submitted_by: "user" });
      setWorkItemId(res.work_item_id);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!workItemId) return;
    async function tick() {
      try {
        setItem(await api.item(workItemId!));
      } catch {}
    }
    tick();
    poll.current = setInterval(tick, 2500);
    return () => clearInterval(poll.current);
  }, [workItemId]);

  const vr = item?.validation_result || {};
  const action = vr.recommended_action;

  async function sendClarification() {
    await api.clarify({ work_item_id: workItemId, answers: clarAnswers });
    setItem(null);
  }
  async function acceptCorrection() {
    // auto-correction already applied server-side once validation passes; just re-poll
    setItem(await api.item(workItemId!));
  }
  async function overrideDuplicate() {
    await api.overrideDuplicate({ work_item_id: workItemId, reason: "Reviewed — not a duplicate" });
    setItem(null);
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="space-y-4">
        <div>
          <h1 className="text-xl font-bold">Mode 2 — Submit Work Item</h1>
          <p className="text-sm text-muted">Validated, enriched, deduped and gated before any Jira / code action.</p>
        </div>

        <Card>
          <div className="space-y-3">
            <div>
              <label className="text-xs text-muted">Type</label>
              <div className="flex flex-wrap gap-2">
                {TYPES.map((t) => (
                  <button
                    key={t}
                    onClick={() => setType(t)}
                    className={`rounded-lg border px-3 py-1.5 text-sm ${type === t ? "border-accent bg-input" : "border-border"}`}
                  >
                    {TYPE_META[t]?.icon} {t}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="text-xs text-muted">Title</label>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Short, specific summary" />
            </div>
            <div>
              <label className="text-xs text-muted">Description</label>
              <Textarea rows={5} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What needs to happen and why" />
            </div>
            {type === "bug" && (
              <div>
                <label className="text-xs text-muted">Reproduction steps</label>
                <Textarea rows={3} value={repro} onChange={(e) => setRepro(e.target.value)} placeholder="1. … 2. … Expected vs actual" />
              </div>
            )}
            <div>
              <label className="text-xs text-muted">Priority</label>
              <Select value={priority} onChange={(e) => setPriority(e.target.value)}>
                {["Highest", "High", "Medium", "Low"].map((p) => <option key={p}>{p}</option>)}
              </Select>
            </div>
            <Button onClick={submit} disabled={busy || !title} className="w-full">
              {busy ? "Submitting…" : "Submit for Validation"}
            </Button>
          </div>
        </Card>

        {item && <ValidationPanel
          item={item}
          action={action}
          vr={vr}
          clarAnswers={clarAnswers}
          setClarAnswers={setClarAnswers}
          sendClarification={sendClarification}
          acceptCorrection={acceptCorrection}
          overrideDuplicate={overrideDuplicate}
        />}
      </div>

      <Card>
        <CardHeader><CardTitle>Live Validation Activity</CardTitle></CardHeader>
        <div className="max-h-[640px] overflow-auto">
          <AgentActivityFeed events={events.filter((e) => e.mode === "ongoing")} />
        </div>
      </Card>
    </div>
  );
}

function ValidationPanel({ item, action, vr, clarAnswers, setClarAnswers, sendClarification, acceptCorrection, overrideDuplicate }: any) {
  const status = item.status;
  if (status === "rejected") {
    return <Banner color="#ef4444" title="Rejected">{vr.reasoning || "This submission was rejected by the QA gatekeeper."}</Banner>;
  }
  if (action === "REQUEST_CLARIFICATION" || status === "needs_clarification") {
    const qs: string[] = vr.clarification_questions || [];
    return (
      <Banner color="#eab308" title="Clarification needed">
        <div className="space-y-2">
          {qs.map((q, i) => (
            <div key={i}>
              <div className="text-sm">{q}</div>
              <Input value={clarAnswers[q] || ""} onChange={(e) => setClarAnswers({ ...clarAnswers, [q]: e.target.value })} placeholder="Your answer" />
            </div>
          ))}
          <Button onClick={sendClarification} variant="amber">Submit answers</Button>
        </div>
      </Banner>
    );
  }
  if (action === "AUTO_CORRECT" && vr.auto_correction) {
    const c = vr.auto_correction;
    return (
      <Banner color="#22c55e" title="Auto-correction proposed">
        <div className="space-y-1 text-sm">
          {c.title && <div className="rounded bg-risk-low/10 px-2 py-1">Title → <b>{c.title}</b></div>}
          {c.description && <div className="rounded bg-risk-low/10 px-2 py-1">Description rewritten</div>}
          <Button onClick={acceptCorrection} variant="success" className="mt-2">Accept & continue</Button>
        </div>
      </Banner>
    );
  }
  if (status === "duplicate_blocked") {
    return (
      <Banner color="#f97316" title="Possible duplicate">
        <div className="text-sm">A near-identical ticket already exists.</div>
        <Button onClick={overrideDuplicate} variant="outline" className="mt-2">Not a duplicate — proceed</Button>
      </Banner>
    );
  }
  if (status === "conflict") {
    return <Banner color="#f97316" title="Conflict detected">This change conflicts with open work or an architecture decision. See the trace for resolution options.</Banner>;
  }
  if (item.jira_key) {
    return (
      <Banner color="#22c55e" title={`Ticket created: ${item.jira_key}`}>
        <div className="flex items-center gap-3 text-sm">
          <Link href={`/trace/${item.jira_key}`} className="text-accent underline">View trace →</Link>
          <Link href="/review" className="text-accent underline">Review queue →</Link>
        </div>
      </Banner>
    );
  }
  return <Banner color="#3b82f6" title={`Status: ${status}`}>Processing through the pipeline…</Banner>;
}

function Banner({ color, title, children }: any) {
  return (
    <div className="rounded-xl border p-4" style={{ borderColor: `${color}55`, background: `${color}12` }}>
      <div className="mb-1 text-sm font-semibold" style={{ color }}>{title}</div>
      <div className="text-white">{children}</div>
    </div>
  );
}
