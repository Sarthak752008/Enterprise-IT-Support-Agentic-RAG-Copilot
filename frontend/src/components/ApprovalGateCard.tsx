"use client";

import { useState } from "react";
import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import { useToast } from "@/components/ui/Toast";
import type { ActionApproval } from "@/types/portal";

interface ApprovalGateCardProps {
  approval: ActionApproval;
  onUpdated: (updated: ActionApproval) => void;
}

function formatExpiryTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function ApprovalGateCard({
  approval,
  onUpdated,
}: ApprovalGateCardProps) {
  const { notify } = useToast();
  const [submitting, setSubmitting] = useState<"approve" | "reject" | null>(
    null
  );

  async function handleDecision(decision: "approve" | "reject") {
    setSubmitting(decision);
    try {
      const updated = await apiClient.decideApproval(approval.id, decision);
      onUpdated(updated);
      notify(
        decision === "approve"
          ? `Simulated action ${updated.action_name} executed and verified.`
          : `Simulated action ${updated.action_name} rejected.`,
        decision === "approve" ? "success" : "info"
      );
    } catch (err) {
      notify(
        err instanceof ApiError
          ? err.detail
          : "Unable to record action approval decision.",
        "error"
      );
    } finally {
      setSubmitting(null);
    }
  }

  const isPending = approval.status === "pending";
  const isExecuted = approval.status === "executed";
  const isRejected = approval.status === "rejected";

  const containerClass = isExecuted
    ? "mt-3 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs text-slate-800"
    : isRejected
    ? "mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700"
    : "mt-3 rounded-lg border border-amber-200 bg-amber-50/70 p-3.5 text-xs text-slate-800";

  const badgeClass = isExecuted
    ? "border-emerald-300 bg-emerald-100 text-emerald-800"
    : isRejected
    ? "border-rose-200 bg-rose-50 text-rose-700"
    : "border-amber-300 bg-amber-100 text-amber-800";

  return (
    <div className={containerClass} data-testid="approval-gate-card">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-slate-900">
          {isExecuted ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
          ) : isRejected ? (
            <XCircle className="h-4 w-4 text-rose-700 shrink-0" />
          ) : (
            <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0" />
          )}
          <span>Approval Gate: {approval.action_name.replace(/_/g, " ")}</span>
        </div>
        <span
          className={`rounded border px-2 py-0.5 text-[11px] font-medium capitalize ${badgeClass}`}
        >
          {approval.status}
        </span>
      </div>

      <p className="mt-2 leading-relaxed">
        <span className="font-semibold text-slate-900">Reason: </span>
        {approval.reason}
      </p>
      <p className="mt-1 leading-relaxed">
        <span className="font-semibold text-slate-900">Simulated impact: </span>
        {approval.impact_summary}
      </p>

      <pre className="mt-2 overflow-x-auto rounded border border-slate-200 bg-white px-2.5 py-2 font-mono text-[11px] text-slate-800">
        {JSON.stringify(approval.parameters)}
      </pre>

      {isPending ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={submitting !== null}
            onClick={() => handleDecision("approve")}
            className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {submitting === "approve"
              ? "Executing..."
              : "Approve simulated action"}
          </button>
          <button
            type="button"
            disabled={submitting !== null}
            onClick={() => handleDecision("reject")}
            className="rounded-md border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
          >
            {submitting === "reject" ? "Rejecting..." : "Reject"}
          </button>
          <span className="text-[11px] text-slate-600">
            Expires {formatExpiryTime(approval.expires_at)}
          </span>
        </div>
      ) : null}

      {isExecuted && approval.verification && approval.verification.status ? (
        <div className="mt-2.5 rounded border border-emerald-200 bg-white p-2.5 text-[11px] text-slate-700">
          <p className="font-semibold text-emerald-800">
            Post-action verification: {approval.verification.status}
          </p>
          <p className="mt-0.5">
            {(approval.verification as { detail?: string; summary?: string })
              .detail ??
              approval.verification.summary ??
              "Post-action verification probe completed."}
          </p>
          {Array.isArray(approval.verification.checks) &&
          approval.verification.checks.length > 0 ? (
            <ul className="mt-1 list-disc pl-4 space-y-0.5 text-slate-600">
              {approval.verification.checks.map((check) => (
                <li key={check}>{check}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
