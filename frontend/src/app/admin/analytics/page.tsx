"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type {
  BenchmarkResult,
  ObservabilityMetrics,
  ProactiveInsights,
} from "@/types/portal";

export default function AdminAnalyticsPage() {
  const { notify } = useToast();
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [insights, setInsights] = useState<ProactiveInsights | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkResult | null>(null);
  const [runningBench, setRunningBench] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.getObservabilityMetrics(),
      apiClient.getProactiveInsights(),
    ])
      .then(([met, ins]) => {
        setMetrics(met);
        setInsights(ins);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load metrics.")
      )
      .finally(() => setLoading(false));
  }

  async function handleRunBenchmark() {
    setRunningBench(true);
    try {
      const res = await apiClient.runRagBenchmark();
      setBenchmark(res);
      notify(`RAG Benchmark complete: Recall@5 = ${res.recall_at_5}`, "success");
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to run RAG benchmark.",
        "error"
      );
    } finally {
      setRunningBench(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <AdminShell section="Analytics">
      <PageHeader
        title="Analytics & AI Monitoring"
        description="Measured request volume, route distribution, latency, proactive incident detection, and RAG evaluation."
        actions={
          <button
            type="button"
            disabled={runningBench}
            onClick={handleRunBenchmark}
            className="rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {runningBench ? "Running Benchmark..." : "Run RAG Benchmark"}
          </button>
        }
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
                Cache Hit / Self-Service
              </p>
              <p className="mt-1 text-xl font-semibold text-emerald-700">
                {insights
                  ? `${insights.cache_stats.hit_rate_pct}% / ${insights.self_service_resolution_rate_pct}%`
                  : "—"}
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

          {benchmark ? (
            <section
              aria-label="RAG Evaluation Results"
              className="rounded-lg border border-blue-200 bg-blue-50/50 p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  RAG Evaluation &amp; Cost Results ({benchmark.queries_evaluated} Golden Queries)
                </h2>
                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="rounded border border-emerald-200 bg-white px-2.5 py-1 font-semibold text-emerald-800">
                    Recall@5: {benchmark.recall_at_5}
                  </span>
                  <span className="rounded border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-800">
                    Faithfulness: {benchmark.faithfulness_rate_pct}%
                  </span>
                  <span className="rounded border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-800">
                    Avg Retrieval: {benchmark.avg_retrieval_ms} ms
                  </span>
                  <span className="rounded border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-800">
                    Est. Cost Savings: {benchmark.estimated_cost_savings_pct}%
                  </span>
                </div>
              </div>
            </section>
          ) : null}

          {insights ? (
            <section
              aria-label="Proactive Incident Detection"
              className="rounded-lg border border-slate-200 bg-white p-4 space-y-3"
            >
              <h2 className="text-sm font-semibold text-slate-900">
                Proactive Issue Detection &amp; Knowledge Freshness
              </h2>
              {insights.incident_alerts.length === 0 ? (
                <p className="text-xs text-slate-600">
                  No emerging incident clusters detected. All monitored IT categories are nominal.
                </p>
              ) : (
                <div className="space-y-2">
                  {insights.incident_alerts.map((alert) => (
                    <div
                      key={alert.title}
                      className="rounded-md border border-amber-200 bg-amber-50/60 p-3 text-xs"
                    >
                      <p className="font-semibold text-amber-900">
                        [{alert.severity.toUpperCase()}] {alert.title}
                      </p>
                      <p className="mt-0.5 text-amber-800">{alert.recommendation}</p>
                    </div>
                  ))}
                </div>
              )}
              {insights.stale_documents.length > 0 ? (
                <p className="text-xs text-rose-700">
                  {insights.stale_documents.length} knowledge document(s) have not been reviewed in 90+ days.
                </p>
              ) : (
                <p className="text-xs text-emerald-700">
                  All indexed knowledge documents are within the 90-day freshness window.
                </p>
              )}
            </section>
          ) : null}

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
