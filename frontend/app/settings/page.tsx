"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Card, CardHeader, CardTitle, Button, Input, Select, Skeleton, Badge } from "@/components/ui";

export default function SettingsPage() {
  const [settings, setSettings] = useState<any>(null);
  const [provider, setProvider] = useState("claude");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [obs, setObs] = useState<any>(null);

  async function load() {
    const s = await api.settings();
    setSettings(s);
    setProvider(s.llm_provider);
    setModel(s.model);
    try { setObs(await api.obsStats()); } catch {}
  }
  useEffect(() => { load(); }, []);

  async function save() {
    await api.switchProvider({ provider, model: model || undefined, api_key: apiKey || undefined, base_url: baseUrl || undefined });
    setApiKey("");
    load();
  }

  if (!settings) return <Card><Skeleton className="h-64" /></Card>;
  const integ = settings.integrations || {};

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Settings</h1>

      <Card>
        <CardHeader><CardTitle>LLM Provider</CardTitle></CardHeader>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div>
            <label className="text-xs text-muted">Provider</label>
            <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
              {settings.providers.map((p: string) => <option key={p} value={p}>{p}</option>)}
            </Select>
          </div>
          <div>
            <label className="text-xs text-muted">Model</label>
            <Input value={model} onChange={(e) => setModel(e.target.value)} placeholder="model name" />
          </div>
          {provider !== "ollama" ? (
            <div>
              <label className="text-xs text-muted">API Key (leave blank to keep current)</label>
              <Input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="••••••••" />
            </div>
          ) : (
            <div>
              <label className="text-xs text-muted">Ollama base URL</label>
              <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="http://localhost:11434" />
            </div>
          )}
        </div>
        <Button onClick={save} className="mt-3">Switch Provider</Button>
      </Card>

      <Card>
        <CardHeader><CardTitle>Integration Health</CardTitle></CardHeader>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
          <Health name="LLM" ok={integ.llm?.available} detail={`${integ.llm?.provider}/${integ.llm?.model}`} />
          <Health name="Jira" ok={integ.jira?.connected} detail={integ.jira?.mode} />
          <Health name="GitHub" ok={integ.github?.connected} detail={integ.github?.mode} />
          <Health name="OpenHands" ok={integ.openhands?.connected} detail={integ.openhands?.mode} />
          <Health name="LangFuse" ok={integ.langfuse?.enabled} detail={integ.langfuse?.host} />
        </div>
      </Card>

      <Card>
        <CardHeader><CardTitle>LangFuse Summary</CardTitle></CardHeader>
        {obs ? (
          <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
            <KV k="Calls Today" v={obs.calls?.today} />
            <KV k="Total Calls" v={obs.total_calls} />
            <KV k="Cost (month)" v={`$${(obs.total_estimated_cost_month || 0).toFixed(4)}`} />
            <KV k="Most Used" v={obs.most_used_agent || "—"} />
          </div>
        ) : <Skeleton className="h-12" />}
      </Card>

      <Card>
        <CardHeader><CardTitle>Pipeline Policy</CardTitle></CardHeader>
        <pre className="overflow-auto rounded-lg bg-input p-3 text-xs">{JSON.stringify(settings.pipeline, null, 2)}</pre>
      </Card>
    </div>
  );
}

function Health({ name, ok, detail }: { name: string; ok?: boolean; detail?: string }) {
  return (
    <div className="rounded-lg border border-border p-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">{name}</span>
        <Badge color={ok ? "#22c55e" : "#eab308"}>{ok ? "connected" : "shadow"}</Badge>
      </div>
      <div className="mt-1 truncate text-xs text-muted">{detail}</div>
    </div>
  );
}
function KV({ k, v }: { k: string; v: any }) {
  return <div className="rounded-lg border border-border p-3"><div className="text-xs text-muted">{k}</div><div className="mt-1 font-semibold">{v ?? 0}</div></div>;
}
