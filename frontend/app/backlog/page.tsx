"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Card, Button, Select, Skeleton } from "@/components/ui";
import { StatusBadge, RiskBadge } from "@/components/StatusBadge";
import { TYPE_META, timeAgo } from "@/lib/utils";

export default function BacklogPage() {
  const [items, setItems] = useState<any[] | null>(null);
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");

  async function load() {
    const q = new URLSearchParams();
    if (status) q.set("status", status);
    if (type) q.set("type", type);
    const res = await api.backlog(q.toString() ? `?${q}` : "");
    setItems(res.items);
  }
  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [status, type]);

  async function execute(id: string) {
    await api.execute(id);
    load();
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Backlog</h1>
        <div className="flex gap-2">
          <Select value={type} onChange={(e) => setType(e.target.value)} className="w-36">
            <option value="">All types</option>
            {Object.keys(TYPE_META).map((t) => <option key={t} value={t}>{t}</option>)}
          </Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-44">
            <option value="">All statuses</option>
            {["ready", "executing", "awaiting_gate", "in_review", "needs_review", "rejected", "escalated", "done"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </Select>
        </div>
      </div>

      <Card className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-xs text-muted">
            <tr>
              <th className="px-4 py-3">Key</th>
              <th className="px-4 py-3">Title</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Risk</th>
              <th className="px-4 py-3">Pts</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Age</th>
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody>
            {!items &&
              [1, 2, 3, 4].map((i) => (
                <tr key={i} className="border-b border-border">
                  <td colSpan={8} className="px-4 py-3"><Skeleton /></td>
                </tr>
              ))}
            {items?.map((it) => (
              <tr key={it.id} className="border-b border-border hover:bg-input/40">
                <td className="px-4 py-3 font-mono text-accent">
                  {it.jira_key ? <Link href={`/trace/${it.jira_key}`}>{it.jira_key}</Link> : "—"}
                </td>
                <td className="px-4 py-3">{it.title}</td>
                <td className="px-4 py-3">{TYPE_META[it.type]?.icon} {it.type}</td>
                <td className="px-4 py-3"><RiskBadge risk={it.risk_level} /></td>
                <td className="px-4 py-3">{it.story_points ?? "—"}</td>
                <td className="px-4 py-3"><StatusBadge status={it.status} /></td>
                <td className="px-4 py-3 text-muted">{timeAgo(it.created_at)}</td>
                <td className="px-4 py-3">
                  {["ready"].includes(it.status) && (
                    <Button variant="outline" onClick={() => execute(it.id)}>Execute</Button>
                  )}
                </td>
              </tr>
            ))}
            {items && !items.length && (
              <tr><td colSpan={8} className="px-4 py-8 text-center text-muted">No items yet.</td></tr>
            )}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
