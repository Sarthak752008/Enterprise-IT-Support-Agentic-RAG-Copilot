type Priority = "P1" | "P2" | "P3" | "P4";

const PRIORITY_CLASSES: Record<Priority, string> = {
  P1: "bg-rose-50 text-rose-700 border-rose-200",
  P2: "bg-amber-50 text-amber-700 border-amber-200",
  P3: "bg-blue-50 text-blue-700 border-blue-200",
  P4: "bg-slate-100 text-slate-600 border-slate-200",
};

const PRIORITY_TITLES: Record<Priority, string> = {
  P1: "P1 — Critical Priority (Immediate attention)",
  P2: "P2 — High Priority",
  P3: "P3 — Medium Priority",
  P4: "P4 — Low Priority",
};

export function PriorityBadge({ priority }: { priority: Priority }) {
  return (
    <span
      title={PRIORITY_TITLES[priority]}
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-mono font-semibold ${PRIORITY_CLASSES[priority]}`}
    >
      {priority}
    </span>
  );
}
