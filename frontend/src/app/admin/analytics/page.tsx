"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type { ObservabilityMetrics } from "@/types/portal";

export default function AdminAnalyticsPage() {
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    apiClient
      .getObservabilityMetrics()
      .then(setMetrics)
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load metrics.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <AdminShell section="Analytics">
      <PageHeader
        title="Analytics & AI Monitoring"
        description="Measured request volume, route distribution, latency, and token usage from persisted records."
      />

      {loading ? (
        <LoadingState label="Loading observability metrics..." />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : metrics ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                AI Responses
              </p>
              <p className="mt-1 text-xl font-semibold text-slate-900">
                {metrics.total_ai_requests}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                Avg / p95 Latency
              </p>
              <p className="mt-1 text-xl font-semibold text-slate-900">
                {metrics.average_latency_ms !== null
                  ? `${metrics.average_latency_ms} / ${metrics.p95_latency_ms} ms`
                  : "—"}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                Tokens (Prompt / Comp)
              </p>
              <p className="mt-1 text-xl font-semibold text-slate-900">
                {metrics.total_prompt_tokens} / {metrics.total_completion_tokens}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase text-slate-500">
                SLA At-Risk / Breached
              </p>
              <p className="mt-1 text-xl font-semibold text-rose-700">
                {metrics.at_risk_or_breached_sla}
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">
                Source Route Distribution
              </h2>
              {Object.keys(metrics.source_counts).length === 0 ? (
                <p className="text-xs text-slate-500">No AI requests recorded yet.</p>
              ) : (
                <dl className="space-y-2 text-xs">
                  {Object.entries(metrics.source_counts).map(([k, v]) => (
                    <div key={k} className="flex justify-between">
                      <dt className="font-mono text-slate-600">{k}</dt>
                      <dd className="font-semibold text-slate-900">{v}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">
                Answer Verification Status
              </h2>
              {Object.keys(metrics.verification_counts).length === 0 ? (
                <p className="text-xs text-slate-500">No verification records yet.</p>
              ) : (
                <dl className="space-y-2 text-xs">
                  {Object.entries(metrics.verification_counts).map(([k, v]) => (
                    <div key={k} className="flex justify-between">
                      <dt className="font-mono text-slate-600">{k}</dt>
                      <dd className="font-semibold text-slate-900">{v}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </AdminShell>
  );
}
