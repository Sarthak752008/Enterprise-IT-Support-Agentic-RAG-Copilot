import { Clock } from "lucide-react";

interface MilestonePlaceholderProps {
  feature: string;
  milestone: string;
  description: string;
}

export function MilestonePlaceholder({
  feature,
  milestone,
  description,
}: MilestonePlaceholderProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6">
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-600">
          <Clock className="h-4 w-4" aria-hidden="true" />
        </div>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">{feature}</h2>
            <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-mono text-slate-600">
              Scheduled for {milestone}
            </span>
          </div>
          <p className="mt-1.5 text-sm text-slate-600">{description}</p>
        </div>
      </div>
    </div>
  );
}
