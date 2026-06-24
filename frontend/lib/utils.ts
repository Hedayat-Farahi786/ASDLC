import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const RISK_COLORS: Record<string, string> = {
  low: "#22c55e",
  medium: "#eab308",
  high: "#f97316",
  critical: "#ef4444",
};

export const TYPE_META: Record<string, { icon: string; color: string }> = {
  bug: { icon: "🐛", color: "#ef4444" },
  feature: { icon: "✨", color: "#22c55e" },
  change: { icon: "🔄", color: "#3b82f6" },
  refactor: { icon: "♻️", color: "#a855f7" },
  chore: { icon: "📋", color: "#9ca3af" },
  story: { icon: "📖", color: "#6366f1" },
  epic: { icon: "🏔️", color: "#8b5cf6" },
  task: { icon: "✅", color: "#9ca3af" },
};

export function timeAgo(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso).getTime();
  const s = Math.floor((Date.now() - d) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}
