"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useWebSocket } from "@/lib/ws";
import { Card, CardHeader, CardTitle, Button, Input, Textarea } from "@/components/ui";
import { AgentActivityFeed } from "@/components/AgentActivityFeed";

export default function KickoffPage() {
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const { events } = useWebSocket();

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("project_name", name || "ASDLC Project");
      form.append("text", text);
      files.forEach((f) => form.append("files", f));
      const res = await api.kickoff(form);
      setResult(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="space-y-4">
        <div>
          <h1 className="text-xl font-bold">Mode 1 — Project Kickoff</h1>
          <p className="text-sm text-muted">
            Feed raw knowledge (transcripts, briefs, notes). Agents build the Knowledge Base, generate a Jira backlog and prepare execution.
          </p>
        </div>
        <Card>
          <div className="space-y-3">
            <div>
              <label className="text-xs text-muted">Project name</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Checkout Revamp" />
            </div>
            <div>
              <label className="text-xs text-muted">Brief / transcript text</label>
              <Textarea rows={10} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste meeting transcripts, project briefs, constraints…" />
            </div>
            <div>
              <label className="text-xs text-muted">Upload files (PDF, DOCX, TXT, MD)</label>
              <input
                type="file"
                multiple
                accept=".pdf,.docx,.txt,.md"
                onChange={(e) => setFiles(Array.from(e.target.files || []))}
                className="block w-full text-sm text-muted file:mr-3 file:rounded-md file:border-0 file:bg-input file:px-3 file:py-1.5 file:text-white"
              />
              {files.length > 0 && <div className="mt-1 text-xs text-muted">{files.length} file(s) selected</div>}
            </div>
            <Button onClick={submit} disabled={busy} className="w-full">
              {busy ? "Starting kickoff…" : "🚀 Run Kickoff Pipeline"}
            </Button>
            {error && <div className="rounded-lg border border-risk-critical/40 bg-risk-critical/10 px-3 py-2 text-sm text-risk-critical">{error}</div>}
            {result && (
              <div className="rounded-lg border border-risk-low/40 bg-risk-low/10 px-3 py-2 text-sm">
                Kickoff started for <b>{result.project_name}</b> ({result.source_count} sources). Watch live activity →
              </div>
            )}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Live Kickoff Activity</CardTitle></CardHeader>
        <div className="max-h-[640px] overflow-auto">
          <AgentActivityFeed events={events.filter((e) => e.mode === "kickoff" || e.agent === "Orchestrator")} />
        </div>
      </Card>
    </div>
  );
}
