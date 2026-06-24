"use client";
import { useEffect, useRef, useState } from "react";
import { WS_URL } from "./api";

export type AgentEvent = {
  event: string;
  mode?: string;
  agent?: string;
  tool_used?: string;
  action?: string;
  ticket?: string;
  status?: string;
  risk_level?: string;
  run_number?: number;
  timestamp?: string;
  detail?: string;
  llm_provider?: string;
  llm_model?: string;
  requires_action?: boolean;
  action_url?: string;
  [k: string]: any;
};

export function useWebSocket(max = 200) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const ref = useRef<WebSocket | null>(null);
  const retry = useRef(0);

  useEffect(() => {
    let closed = false;
    function connect() {
      try {
        const ws = new WebSocket(WS_URL);
        ref.current = ws;
        ws.onopen = () => {
          setConnected(true);
          retry.current = 0;
        };
        ws.onmessage = (e) => {
          try {
            const data = JSON.parse(e.data);
            if (data.event === "pong") return;
            setEvents((prev) => [data, ...prev].slice(0, max));
          } catch {}
        };
        ws.onclose = () => {
          setConnected(false);
          if (!closed) {
            const delay = Math.min(1000 * 2 ** retry.current, 15000);
            retry.current += 1;
            setTimeout(connect, delay);
          }
        };
        ws.onerror = () => ws.close();
      } catch {
        setTimeout(connect, 2000);
      }
    }
    connect();
    return () => {
      closed = true;
      ref.current?.close();
    };
  }, [max]);

  return { events, connected };
}
