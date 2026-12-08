"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type { ObservabilityMetrics, RolePortalSummary } from "@/types/portal";

export default function AdminOverviewPage() {
  const [summary, setSummary] = useState<RolePortalSummary | null>(null);
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function loadOverview() {
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.getPortalSummary("admin-summary"),
      apiClient.getObservabilityMetrics(),
    ])
      .then(([sum, met]) => {
        setSummary(sum);
        setMetrics(met);
      })
      .catch((err) => {
        setError(
          err instanceof ApiError ? err.detail : "Unable to load admin overview."
        );
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadOverview();
  }, []);

  return (
    <AdminShell section="Overview">
      <PageHeader
        title="Overview"
        description="Manage your organization's users, IT knowledge documents, SLA policies, and live system health."
        actions={
          <Link
            href="/admin/users"
            className="rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Manage Users
          </Link>
        }
      />

      {loading ? (
        <LoadingState label="Loading organization overview..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadOverview} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Organization
            </p>
            <p className="mt-1 text-base font-semibold text-slate-900">
              {summary?.organization_name}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Active Users
            </p>
            <p className="mt-1 text-base font-semibold text-slate-900">
              {summary?.active_users_in_org ?? 0}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Indexed Documents
            </p>
            <p className="mt-1 text-base font-semibold text-slate-900">
              {metrics?.indexed_documents ?? 0}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Unresolved Tickets
            </p>
            <p className="mt-1 text-base font-semibold text-slate-900">
              {metrics?.unresolved_tickets ?? 0}
            </p>
          </div>
        </div>
      )}
    </AdminShell>
  );
}
