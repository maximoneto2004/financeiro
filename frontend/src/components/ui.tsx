import { useState, type ReactNode } from "react";
import { usePersistentState } from "../lib/storage";
import type { Owner } from "../modules/finance/api";

const ownerOptions: { value: Owner; label: string }[] = [
  { value: "all", label: "Tudo" },
  { value: "PF", label: "PF" },
  { value: "PJ", label: "PJ" },
];

export function OwnerToggle({ value, onChange }: { value: Owner; onChange: (o: Owner) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
      {ownerOptions.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
            value === option.value ? "bg-teal-700 text-white" : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Card({
  title,
  action,
  children,
  className = "",
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}>
      {(title || action) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title && <h2 className="font-semibold">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({
  label,
  value,
  tone = "text-slate-900",
  hint,
}: {
  label: string;
  value: string;
  tone?: string;
  hint?: ReactNode;
}) {
  return (
    <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className={`mt-1 text-lg font-semibold tabular-nums sm:text-2xl ${tone}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" }) {
  const styles = {
    primary: "bg-teal-700 text-white hover:bg-teal-800 disabled:bg-slate-300",
    ghost: "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50",
    danger: "bg-rose-600 text-white hover:bg-rose-700 disabled:bg-slate-300",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={`rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${styles} ${props.className ?? ""}`}
    >
      {children}
    </button>
  );
}

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: string }) {
  const tones: Record<string, string> = {
    slate: "bg-slate-100 text-slate-700",
    green: "bg-emerald-100 text-emerald-800",
    red: "bg-rose-100 text-rose-800",
    amber: "bg-amber-100 text-amber-900",
    blue: "bg-sky-100 text-sky-800",
  };
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${tones[tone]}`}>
      {children}
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-500">{children}</p>;
}

export interface TabItem<K extends string> {
  key: K;
  label: string;
  badge?: ReactNode;
}

/** Underlined tabs; scroll sideways on small screens. */
export function Tabs<K extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: TabItem<K>[];
  value: K;
  onChange: (key: K) => void;
}) {
  return (
    <div className="-mx-1 overflow-x-auto border-b border-slate-200" role="tablist">
      <div className="flex min-w-max gap-1 px-1">
        {tabs.map((tab) => {
          const active = tab.key === value;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(tab.key)}
              className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition ${
                active
                  ? "border-teal-700 text-teal-800"
                  : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800"
              }`}
            >
              {tab.label}
              {tab.badge}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${open ? "rotate-90" : ""}`}
    >
      <path d="M7 4l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

/**
 * Card that opens and closes with an arrow (▸ closed, ▾ open). The summary stays visible
 * when closed, so the main number is readable without opening. The state is remembered.
 */
export function Collapsible({
  id,
  title,
  summary,
  action,
  defaultOpen = true,
  children,
  className = "",
}: {
  id: string;
  title: ReactNode;
  summary?: ReactNode;
  action?: ReactNode;
  defaultOpen?: boolean;
  children: ReactNode;
  className?: string;
}) {
  const [open, setOpen] = usePersistentState(`open:${id}`, defaultOpen);
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      <div className="flex items-center gap-3 px-5 py-4">
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="flex min-w-0 flex-1 items-center gap-2 text-left"
        >
          <Chevron open={open} />
          <h2 className="font-semibold">{title}</h2>
          {summary && (
            <span className="ml-auto hidden truncate pl-3 text-sm text-slate-500 tabular-nums sm:block">
              {summary}
            </span>
          )}
        </button>
        {action && open && <div className="shrink-0">{action}</div>}
      </div>
      {open && <div className="border-t border-slate-100 px-5 pt-4 pb-5">{children}</div>}
    </section>
  );
}

/** A row that expands in place (arrow on the left), for lists with details. */
export function ExpandableRow({
  header,
  children,
  defaultOpen = false,
}: {
  header: ReactNode;
  children?: ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  if (!children) return <div className="flex items-center gap-2 py-2 pl-6">{header}</div>;
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 py-2 text-left hover:bg-slate-50"
      >
        <Chevron open={open} />
        <div className="min-w-0 flex-1">{header}</div>
      </button>
      {open && <div className="pb-2 pl-6">{children}</div>}
    </div>
  );
}
