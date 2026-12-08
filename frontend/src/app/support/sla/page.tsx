"use client";

import { useEffect, useState } from "react";
import { SupportShell } from "@/components/portals/SupportShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type { SLAPolicy, TicketSummary } from "@/types/portal";

export default function SupportSlaPage() {
  const [policies, setPolicies] = useState<SLAPolicy[]>([]);
  const [summary, setSummary] = useState<TicketSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function loadData() {
    setLoading(true);
    setError(null);
    Promise.all([apiClient.listSlaPolicies(), apiClient.getTicketsSummary()])
      .then(([pols, sum]) => {
        setPolicies(pols);
        setSummary(sum);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load SLA overview.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadData();
  }, []);

  return (
    <SupportShell section="SLA Overview">
      <PageHeader
        title="SLA Overview"
        description="Configured P1–P4 response/resolution targets and live SLA risk counts."
      />

      {loading ? (
        <LoadingState label="Loading SLA metrics..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                Active Tickets
              </p>
              <p className="mt-1 text-xl font-semibold text-slate-900">
                {(summary?.open_tickets ?? 0) + (summary?.in_progress_tickets ?? 0)}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                At-Risk / Breached
              </p>
              <p className="mt-1 text-xl font-semibold text-rose-700">
                {summary?.at_risk_or_breached_sla ?? 0}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                Resolved / Closed
              </p>
              <p className="mt-1 text-xl font-semibold text-emerald-700">
                {summary?.resolved_tickets ?? 0}
              </p>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">First Response Target</th>
                  <th className="px-4 py-3">Resolution Target</th>
                  <th className="px-4 py-3">Business Hours</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {policies.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={p.priority} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      {p.first_response_minutes} min
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      {p.resolution_minutes} min
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {p.business_hours_only
                        ? `${p.business_start_hour}:00–${p.business_end_hour}:00 (${p.timezone_name})`
                        : "24/7"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge
                        label={p.enabled ? "Enabled" : "Disabled"}
                        variant={p.enabled ? "active" : "inactive"}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </SupportShell>
  );
}
