const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

async function req<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    ...opts,
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  base: API,

  // dashboard / backlog
  summary: () => req("/api/backlog/summary"),
  backlog: (q = "") => req(`/api/backlog${q}`),
  item: (id: string) => req(`/api/backlog/item/${id}`),

  // kickoff (multipart)
  kickoff: async (form: FormData) => {
    const res = await fetch(`${API}/api/kickoff`, { method: "POST", body: form });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },
  kickoffStatus: (pid: string) => req(`/api/kickoff/status/${pid}`),

  // submit (mode 2)
  submit: (body: any) => req("/api/submit", { method: "POST", body: JSON.stringify(body) }),
  clarify: (body: any) => req("/api/submit/clarify", { method: "POST", body: JSON.stringify(body) }),
  split: (workItemId: string, subItems: any[]) =>
    req(`/api/submit/split?work_item_id=${workItemId}`, { method: "POST", body: JSON.stringify(subItems) }),
  overrideDuplicate: (body: any) =>
    req("/api/submit/duplicate/override", { method: "POST", body: JSON.stringify(body) }),

  // pipeline
  execute: (id: string) => req(`/api/pipeline/execute/${id}`, { method: "POST" }),
  redo: (id: string, phase: string) => req(`/api/pipeline/redo/${id}?phase=${phase}`, { method: "POST" }),
  runs: (id: string) => req(`/api/pipeline/runs/${id}`),
  activeRuns: () => req("/api/pipeline/active"),

  // knowledge
  projects: () => req("/api/knowledge/projects"),
  knowledge: (pid?: string) => req(pid ? `/api/knowledge/${pid}` : "/api/knowledge"),

  // review
  reviewQueue: () => req("/api/review/queue"),
  reviewDiff: (id: string) => req(`/api/review/diff/${id}`),
  decideGate: (body: any) => req("/api/review/decide", { method: "POST", body: JSON.stringify(body) }),

  // audit / trace
  audit: (q = "") => req(`/api/audit${q}`),
  trace: (key: string) => req(`/api/trace/${key}`),
  tracePdfUrl: (key: string) => `${API}/api/trace/${key}/pdf`,

  // rollback
  rollbackPr: (body: any) => req("/api/rollback/pr", { method: "POST", body: JSON.stringify(body) }),
  rollbackTicket: (body: any) => req("/api/rollback/ticket", { method: "POST", body: JSON.stringify(body) }),
  rollbackProject: (body: any) => req("/api/rollback/project", { method: "POST", body: JSON.stringify(body) }),

  // observability / settings
  obsStats: () => req("/api/observability/stats"),
  settings: () => req("/api/settings"),
  health: () => req("/api/settings/health"),
  switchProvider: (body: any) => req("/api/settings/provider", { method: "POST", body: JSON.stringify(body) }),
};
