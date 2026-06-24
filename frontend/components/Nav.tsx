"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useWebSocket } from "@/lib/ws";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/kickoff", label: "Kickoff" },
  { href: "/backlog", label: "Backlog" },
  { href: "/pipeline", label: "Pipeline" },
  { href: "/knowledge", label: "Knowledge" },
  { href: "/review", label: "Review" },
  { href: "/audit", label: "Audit" },
  { href: "/observability", label: "Observability" },
  { href: "/settings", label: "Settings" },
];

export function Nav() {
  const path = usePathname();
  const [queue, setQueue] = useState(0);
  const [provider, setProvider] = useState<{ provider: string; model: string }>({ provider: "", model: "" });
  const { connected } = useWebSocket(1);

  async function refresh() {
    try {
      const q = await api.reviewQueue();
      setQueue(q.count || 0);
    } catch {}
    try {
      const s = await api.settings();
      setProvider({ provider: s.llm_provider, model: s.model });
    } catch {}
  }
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 8000);
    return () => clearInterval(t);
  }, [path]);

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-page/80 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center gap-4 px-4 py-3">
        <Link href="/" className="text-sm font-bold text-white">
          ASDLC<span className="text-accent">.</span>
        </Link>
        <nav className="flex flex-1 items-center gap-1 overflow-x-auto">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={cn(
                "whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm transition",
                path === l.href ? "bg-input text-white" : "text-muted hover:text-white"
              )}
            >
              {l.label}
              {l.href === "/review" && queue > 0 && (
                <span className="ml-1.5 rounded-full bg-risk-critical px-1.5 py-0.5 text-xs text-white">{queue}</span>
              )}
            </Link>
          ))}
        </nav>
        <Link
          href="/submit"
          className="whitespace-nowrap rounded-lg bg-[#f59e0b] px-3 py-1.5 text-sm font-semibold text-black hover:opacity-90"
        >
          + Submit Work Item
        </Link>
        <a
          href="https://cloud.langfuse.com"
          target="_blank"
          rel="noreferrer"
          title="LangFuse"
          className="rounded-md border border-border px-2 py-1.5 text-xs text-muted hover:text-white"
        >
          🔭 LangFuse
        </a>
        <span
          className="flex items-center gap-1.5 rounded-md border border-border px-2 py-1.5 text-xs"
          title={`${provider.provider} / ${provider.model}`}
        >
          <span className={cn("h-2 w-2 rounded-full", connected ? "bg-risk-low" : "bg-risk-critical")} />
          {provider.provider || "llm"}
        </span>
      </div>
    </header>
  );
}
