"use client";
import { useState } from "react";
import { Dialog } from "./ui";
import { StatusBadge } from "./StatusBadge";

export function TraceTimeline({ timeline }: { timeline: any[] }) {
  const [open, setOpen] = useState<any>(null);
  if (!timeline?.length) return <div className="text-sm text-muted">No execution timeline yet.</div>;
  return (
    <div className="relative ml-3 border-l border-border pl-6">
      {timeline.map((n, i) => (
        <div key={i} className="relative mb-5">
          <span className="absolute -left-[31px] top-1 h-3 w-3 rounded-full bg-accent ring-4 ring-page" />
          <button onClick={() => setOpen(n)} className="w-full rounded-lg border border-border bg-card p-3 text-left hover:bg-input">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-white">{n.node}</span>
                <span className="text-xs text-muted">{n.phase}</span>
                {n.run_number > 1 && <span className="rounded bg-input px-1.5 text-xs text-risk-medium">redo #{n.run_number}</span>}
              </div>
              <StatusBadge status={n.status} />
            </div>
            <div className="mt-1 flex flex-wrap gap-2 text-xs text-muted">
              {n.tool && <span className="font-mono">{n.tool}</span>}
              {n.duration_ms != null && <span>· {n.duration_ms}ms</span>}
              {n.llm_provider && <span>· {n.llm_provider}/{n.llm_model}</span>}
              {n.langfuse_trace_id && <span className="text-accent">· trace {String(n.langfuse_trace_id).slice(0, 8)}</span>}
            </div>
            {n.output_summary && <div className="mt-1 truncate text-xs text-muted">{n.output_summary}</div>}
          </button>
        </div>
      ))}

      <Dialog open={!!open} onClose={() => setOpen(null)} title={`${open?.node} — ${open?.phase}`}>
        {open && (
          <div className="space-y-3 text-sm">
            <Field label="Status"><StatusBadge status={open.status} /></Field>
            {open.langfuse_trace_id && <Field label="LangFuse Trace"><span className="font-mono text-accent">{open.langfuse_trace_id}</span></Field>}
            {open.feedback && <Field label="Feedback">{open.feedback}</Field>}
            <Field label="Input"><pre className="max-h-48 overflow-auto rounded bg-input p-2 text-xs">{JSON.stringify(open.input, null, 2)}</pre></Field>
            <Field label="Output"><pre className="max-h-48 overflow-auto rounded bg-input p-2 text-xs">{JSON.stringify(open.output, null, 2)}</pre></Field>
          </div>
        )}
      </Dialog>
    </div>
  );
}

function Field({ label, children }: { label: string; children: any }) {
  return (
    <div>
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-1">{children}</div>
    </div>
  );
}
