"use client";
import { Badge } from "./ui";

const STATUS_COLOR: Record<string, string> = {
  draft: "#9ca3af",
  validating: "#eab308",
  needs_clarification: "#eab308",
  rejected: "#ef4444",
  duplicate_blocked: "#f97316",
  conflict: "#f97316",
  ready: "#3b82f6",
  awaiting_gate: "#a855f7",
  executing: "#14b8a6",
  needs_review: "#f97316",
  in_review: "#6366f1",
  escalated: "#ef4444",
  done: "#22c55e",
  cancelled: "#6b7280",
  rolled_back: "#6b7280",
  completed: "#22c55e",
  in_progress: "#14b8a6",
  failed: "#ef4444",
  blocked: "#f97316",
  awaiting_human: "#a855f7",
  pending: "#eab308",
};

export function StatusBadge({ status }: { status?: string }) {
  const s = (status || "draft").toLowerCase();
  return <Badge color={STATUS_COLOR[s] || "#9ca3af"}>{s.replace(/_/g, " ")}</Badge>;
}

export function RiskBadge({ risk }: { risk?: string }) {
  const colors: Record<string, string> = {
    low: "#22c55e",
    medium: "#eab308",
    high: "#f97316",
    critical: "#ef4444",
  };
  const r = (risk || "low").toLowerCase();
  return <Badge color={colors[r] || "#9ca3af"}>{r}</Badge>;
}
