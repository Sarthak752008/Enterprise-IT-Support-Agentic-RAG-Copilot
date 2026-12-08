import type { ReactNode } from "react";

type StatusVariant =
  | "active"
  | "inactive"
  | "open"
  | "in_progress"
  | "waiting"
  | "resolved"
  | "closed"
  | "indexed"
  | "awaiting_indexing"
  | "processing"
  | "uploaded"
  | "archived"
  | "failed";

const VARIANT_CLASSES: Record<StatusVariant, string> = {
  active: "bg-emerald-50 text-emerald-700 border-emerald-200",
  indexed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  resolved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  open: "bg-blue-50 text-blue-700 border-blue-200",
  in_progress: "bg-blue-50 text-blue-700 border-blue-200",
  uploaded: "bg-blue-50 text-blue-700 border-blue-200",
  awaiting_indexing: "bg-amber-50 text-amber-700 border-amber-200",
  processing: "bg-amber-50 text-amber-700 border-amber-200",
  waiting: "bg-amber-50 text-amber-700 border-amber-200",
  inactive: "bg-slate-100 text-slate-600 border-slate-200",
  archived: "bg-slate-100 text-slate-600 border-slate-200",
  closed: "bg-slate-100 text-slate-600 border-slate-200",
  failed: "bg-rose-50 text-rose-700 border-rose-200",
};

export function StatusBadge({
  label,
  variant = "active",
}: {
  label: ReactNode;
  variant?: StatusVariant;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${VARIANT_CLASSES[variant]}`}
    >
      {label}
    </span>
  );
}
