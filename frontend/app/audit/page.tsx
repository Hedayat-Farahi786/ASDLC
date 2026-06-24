"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Card, Input, Skeleton } from "@/components/ui";
import { timeAgo } from "@/lib/utils";

export default function AuditPage() {
  const [events, setEvents] = useState<any[] | null>(null);
  const [filter, setFilter] = useState("");

  async function load() {
    const q = filter ? `?ticket_key=${encodeURIComponent(filter)}` : "";
    const r = await api.audit(q);
    setEvents(r.events);
  }
  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [filter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Audit Log</h1>
        <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter by ticket key" className="w-64" />
      </div>
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-xs text-muted">
            <tr>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Event</th>
              <th className="px-4 py-3">Actor</th>
              <th className="px-4 py-3">Ticket</th>
              <th className="px-4 py-3">Description</th>
              <th className="px-4 py-3">LLM</th>
            </tr>
          </thead>
          <tbody>
            {!events && [1, 2, 3, 4, 5].map((i) => (
              <tr key={i} className="border-b border-border"><td colSpan={6} className="px-4 py-3"><Skeleton /></td></tr>
            ))}
            {events?.map((e) => (
              <tr key={e.id} className="border-b border-border hover:bg-input/40">
                <td className="px-4 py-2 text-muted">{timeAgo(e.timestamp)}</td>
                <td className="px-4 py-2 font-mono text-xs text-accent">{e.event_type}</td>
                <td className="px-4 py-2">{e.actor_type}:{e.actor_id}</td>
                <td className="px-4 py-2 font-mono">{e.ticket_key || "—"}</td>
                <td className="px-4 py-2">{e.description}</td>
                <td className="px-4 py-2 text-xs text-muted">{e.llm_provider ? `${e.llm_provider}/${e.llm_model}` : "—"}</td>
              </tr>
            ))}
            {events && !events.length && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-muted">No audit events.</td></tr>
            )}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
