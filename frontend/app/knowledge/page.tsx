"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Card, CardHeader, CardTitle, Select, Skeleton, Tabs } from "@/components/ui";

export default function KnowledgePage() {
  const [projects, setProjects] = useState<any[]>([]);
  const [pid, setPid] = useState("");
  const [kb, setKb] = useState<any>(null);
  const [tab, setTab] = useState("prd");

  useEffect(() => {
    api.projects().then((r) => {
      setProjects(r.projects);
      if (r.projects[0]) setPid(r.projects[0].id);
    });
  }, []);
  useEffect(() => {
    if (!pid) return;
    setKb(null);
    api.knowledge(pid).then(setKb);
  }, [pid]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Knowledge Base</h1>
        <Select value={pid} onChange={(e) => setPid(e.target.value)} className="w-64">
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </Select>
      </div>

      {!kb ? (
        <Card><Skeleton className="h-40" /></Card>
      ) : (
        <Card>
          <Tabs
            active={tab}
            onChange={setTab}
            tabs={[
              { key: "prd", label: "PRD" },
              { key: "arch", label: "Architecture" },
              { key: "personas", label: "Personas" },
              { key: "features", label: "Features" },
              { key: "api", label: "API Contracts" },
              { key: "decisions", label: "Decisions" },
              { key: "context", label: "Context" },
            ]}
          />
          <div className="prose-invert max-w-none text-sm">
            {tab === "prd" && <Json data={kb.prd} empty="No PRD yet — run a kickoff." />}
            {tab === "arch" && <ArchView arch={kb.architecture} />}
            {tab === "personas" && <Json data={kb.personas} />}
            {tab === "features" && <Json data={kb.feature_map} />}
            {tab === "api" && <Json data={kb.api_contracts} />}
            {tab === "decisions" && <Json data={kb.decisions} />}
            {tab === "context" && <Json data={kb.context} />}
          </div>
        </Card>
      )}
    </div>
  );
}

function ArchView({ arch }: { arch: any }) {
  if (!arch || !Object.keys(arch).length) return <div className="text-muted">No architecture yet.</div>;
  return (
    <div className="space-y-4">
      {arch.mermaid_diagram && (
        <div>
          <CardTitle>Component Diagram (Mermaid)</CardTitle>
          <pre className="mt-2 overflow-auto rounded-lg bg-input p-3 text-xs">{arch.mermaid_diagram}</pre>
        </div>
      )}
      <Json data={{ components: arch.components, data_models: arch.data_models, tech_stack: arch.tech_stack }} />
    </div>
  );
}

function Json({ data, empty }: { data: any; empty?: string }) {
  if (!data || (Array.isArray(data) && !data.length) || (typeof data === "object" && !Object.keys(data).length)) {
    return <div className="text-muted">{empty || "No data."}</div>;
  }
  return <pre className="overflow-auto rounded-lg bg-input p-3 text-xs">{JSON.stringify(data, null, 2)}</pre>;
}
