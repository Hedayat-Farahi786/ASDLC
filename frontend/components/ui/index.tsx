"use client";
import * as React from "react";
import { cn } from "@/lib/utils";

// ----------------------------------------------------------------- Card
export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-xl border border-border bg-card p-4", className)} {...props} />;
}
export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("mb-3 flex items-center justify-between", className)} {...props} />;
}
export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold text-white", className)} {...props} />;
}

// ----------------------------------------------------------------- Badge
export function Badge({
  className,
  color,
  children,
}: {
  className?: string;
  color?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", className)}
      style={color ? { backgroundColor: `${color}22`, color, border: `1px solid ${color}55` } : undefined}
    >
      {children}
    </span>
  );
}

// ----------------------------------------------------------------- Button
const variants: Record<string, string> = {
  default: "bg-accent text-white hover:bg-accent/90",
  ghost: "bg-transparent hover:bg-input text-muted hover:text-white",
  outline: "border border-border bg-transparent hover:bg-input text-white",
  danger: "bg-risk-critical text-white hover:opacity-90",
  amber: "bg-[#f59e0b] text-black hover:opacity-90",
  success: "bg-risk-low text-black hover:opacity-90",
};
export function Button({
  className,
  variant = "default",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants }) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition disabled:opacity-50 disabled:cursor-not-allowed",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}

// ----------------------------------------------------------------- Input / Textarea / Select
export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "w-full rounded-lg border border-border bg-input px-3 py-2 text-sm text-white placeholder:text-muted focus:border-accent focus:outline-none",
        props.className
      )}
    />
  );
}
export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={cn(
        "w-full rounded-lg border border-border bg-input px-3 py-2 text-sm text-white placeholder:text-muted focus:border-accent focus:outline-none",
        props.className
      )}
    />
  );
}
export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cn(
        "w-full rounded-lg border border-border bg-input px-3 py-2 text-sm text-white focus:border-accent focus:outline-none",
        props.className
      )}
    />
  );
}

// ----------------------------------------------------------------- Tabs
export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: { key: string; label: string; count?: number }[];
  active: string;
  onChange: (k: string) => void;
}) {
  return (
    <div className="mb-4 flex gap-1 border-b border-border">
      {tabs.map((t) => (
        <button
          key={t.key}
          onClick={() => onChange(t.key)}
          className={cn(
            "px-3 py-2 text-sm font-medium transition",
            active === t.key ? "border-b-2 border-accent text-white" : "text-muted hover:text-white"
          )}
        >
          {t.label}
          {typeof t.count === "number" && t.count > 0 && (
            <span className="ml-1.5 rounded-full bg-input px-1.5 py-0.5 text-xs">{t.count}</span>
          )}
        </button>
      ))}
    </div>
  );
}

// ----------------------------------------------------------------- Progress
export function Progress({ value, color = "#6366f1" }: { value: number; color?: string }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-input">
      <div className="h-full rounded-full transition-all" style={{ width: `${Math.min(100, value)}%`, background: color }} />
    </div>
  );
}

// ----------------------------------------------------------------- Skeleton
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4 w-full", className)} />;
}

// ----------------------------------------------------------------- Dialog
export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onClose}>
      <div
        className="max-h-[85vh] w-full max-w-2xl overflow-auto rounded-xl border border-border bg-card p-5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-base font-semibold text-white">{title}</h3>
          <button onClick={onClose} className="text-muted hover:text-white">✕</button>
        </div>
        <div>{children}</div>
        {footer && <div className="mt-5 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  );
}

// ----------------------------------------------------------------- Separator
export function Separator() {
  return <div className="my-3 h-px w-full bg-border" />;
}
