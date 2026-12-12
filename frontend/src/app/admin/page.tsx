"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type {
  ObservabilityMetrics,
  RolePortalSummary,
  SystemStatus,
} from "@/types/portal";

export default function AdminOverviewPage() {
  const [summary, setSummary] = useState<RolePortalSummary | null>(null);
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function loadOverview() {
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.getPortalSummary("admin-summary"),
      apiClient.getObservabilityMetrics(),
      apiClient.getSystemStatus(),
    ])
      .then(([sum, met, sys]) => {
        setSummary(sum);
        setMetrics(met);
        setSystemStatus(sys);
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
        <div className="space-y-4">
          {systemStatus ? (
            <section
              aria-label="System Operational Summary"
              className="rounded-lg border border-slate-200 bg-white p-4"
            >
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                System Operational Summary
              </p>
              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
                <span
                  className={`rounded border px-2.5 py-1 font-medium ${
                    systemStatus.mongodb_status === "connected"
                      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                      : "border-slate-200 bg-slate-50 text-slate-700"
                  }`}
                >
                  MongoDB:{" "}
                  {systemStatus.mongodb_status === "connected"
                    ? "Connected"
                    : systemStatus.mongodb_status === "unreachable"
                    ? "Unreachable"
                    : "Not Configured"}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Primary DB: {systemStatus.primary_database}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  LLM Mode: {systemStatus.llm_mode}
                </span>
                {systemStatus.llm_providers ? (
                  <>
                    <span
                      className={`rounded border px-2.5 py-1 font-medium ${
                        systemStatus.llm_providers.groq.status === "configured"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      Groq: {systemStatus.llm_providers.groq.status}
                    </span>
                    <span
                      className={`rounded border px-2.5 py-1 font-medium ${
                        systemStatus.llm_providers.gemini.status === "configured"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      Gemini: {systemStatus.llm_providers.gemini.status}
                    </span>
                    <span
                      className={`rounded border px-2.5 py-1 font-medium ${
                        systemStatus.llm_providers.ollama.status === "connected"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      Ollama: {systemStatus.llm_providers.ollama.status}
                    </span>
                  </>
                ) : null}
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Vector Store: {systemStatus.vector_store}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Users: {systemStatus.users}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Conversations: {systemStatus.conversations}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Tickets: {systemStatus.tickets}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Shared Docs: {systemStatus.shared_docs}
                </span>
                <span className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                  Private Uploads: {systemStatus.private_uploads}
                </span>
              </div>
            </section>
          ) : null}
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
        </div>
      )}
    </AdminShell>
  );
}
