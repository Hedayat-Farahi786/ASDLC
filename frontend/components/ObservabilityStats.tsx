"use client";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, CartesianGrid } from "recharts";
import { Card, CardHeader, CardTitle } from "./ui";

export function ObservabilityStats({ stats }: { stats: any }) {
  const latency = Object.entries(stats.avg_latency_ms_by_agent || {}).map(([agent, ms]) => ({ agent, ms }));
  const cost = Object.entries(stats.cost_by_agent || {}).map(([agent, c]) => ({ agent, cost: c }));
  const tokens = Object.entries(stats.token_usage_over_time || {}).map(([date, t]) => ({ date, tokens: t }));

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Calls Today" value={stats.calls?.today} />
        <Stat label="Calls This Week" value={stats.calls?.week} />
        <Stat label="Est. Cost (month)" value={`$${(stats.total_estimated_cost_month || 0).toFixed(4)}`} />
        <Stat label="Most Used Agent" value={stats.most_used_agent || "—"} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Avg Latency per Agent (ms)</CardTitle></CardHeader>
          <Chart>
            <BarChart data={latency}>
              <XAxis dataKey="agent" tick={{ fill: "#a1a1aa", fontSize: 10 }} />
              <YAxis tick={{ fill: "#a1a1aa", fontSize: 10 }} />
              <Tooltip contentStyle={{ background: "#1a1a1a", border: "1px solid #2a2a2a" }} />
              <Bar dataKey="ms" fill="#6366f1" />
            </BarChart>
          </Chart>
        </Card>
        <Card>
          <CardHeader><CardTitle>Est. Cost per Agent ($)</CardTitle></CardHeader>
          <Chart>
            <BarChart data={cost}>
              <XAxis dataKey="agent" tick={{ fill: "#a1a1aa", fontSize: 10 }} />
              <YAxis tick={{ fill: "#a1a1aa", fontSize: 10 }} />
              <Tooltip contentStyle={{ background: "#1a1a1a", border: "1px solid #2a2a2a" }} />
              <Bar dataKey="cost" fill="#22c55e" />
            </BarChart>
          </Chart>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Token Usage Over Time</CardTitle></CardHeader>
        <Chart>
          <LineChart data={tokens}>
            <CartesianGrid stroke="#2a2a2a" />
            <XAxis dataKey="date" tick={{ fill: "#a1a1aa", fontSize: 10 }} />
            <YAxis tick={{ fill: "#a1a1aa", fontSize: 10 }} />
            <Tooltip contentStyle={{ background: "#1a1a1a", border: "1px solid #2a2a2a" }} />
            <Line type="monotone" dataKey="tokens" stroke="#f59e0b" />
          </LineChart>
        </Chart>
      </Card>

      <Card>
        <CardHeader><CardTitle>Most Expensive Tickets</CardTitle></CardHeader>
        <div className="space-y-1 text-sm">
          {(stats.most_expensive_tickets || []).map((t: any, i: number) => (
            <div key={i} className="flex justify-between"><span className="font-mono text-accent">{t.ticket}</span><span className="text-muted">${t.cost.toFixed(5)}</span></div>
          ))}
          {!(stats.most_expensive_tickets || []).length && <div className="text-muted">No data yet.</div>}
        </div>
      </Card>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: any }) {
  return (
    <Card>
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-1 text-2xl font-bold">{value ?? 0}</div>
    </Card>
  );
}
function Chart({ children }: { children: any }) {
  return <div className="h-56"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>;
}
