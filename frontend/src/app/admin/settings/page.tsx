"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { ITSMIntegration, SLAPolicy } from "@/types/portal";

const ITSM_LABELS: Record<string, string> = {
  servicenow: "ServiceNow ITSM",
  jira: "Jira Service Management",
  microsoft_365: "Microsoft 365 / Teams",
};

export default function AdminSettingsPage() {
  const { notify } = useToast();
  const [policies, setPolicies] = useState<SLAPolicy[]>([]);
  const [itsmList, setItsmList] = useState<ITSMIntegration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);

  function loadPolicies() {
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.listSlaPolicies(),
      apiClient.listItsmIntegrations(),
    ])
      .then(([pols, itsms]) => {
        setPolicies(pols);
        setItsmList(itsms);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load settings.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadPolicies();
  }, []);

  function updateLocal(id: string, patch: Partial<SLAPolicy>) {
    setPolicies((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)));
  }

  function updateItsmLocal(
    provider: ITSMIntegration["provider"],
    patch: Partial<ITSMIntegration>
  ) {
    setItsmList((prev) =>
      prev.map((item) => (item.provider === provider ? { ...item, ...patch } : item))
    );
  }

  async function handleSave(policy: SLAPolicy) {
    setSavingId(policy.id);
    try {
      const updated = await apiClient.updateSlaPolicy(policy.priority, {
        first_response_minutes: policy.first_response_minutes,
        resolution_minutes: policy.resolution_minutes,
        business_hours_only: policy.business_hours_only,
        business_start_hour: policy.business_start_hour,
        business_end_hour: policy.business_end_hour,
        timezone_name: policy.timezone_name,
        enabled: policy.enabled,
      });
      setPolicies((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      notify(`Saved ${updated.priority} SLA policy.`, "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to save SLA policy.", "error");
    } finally {
      setSavingId(null);
    }
  }

  async function handleSaveItsm(item: ITSMIntegration) {
    setSavingId(item.id);
    try {
      const updated = await apiClient.updateItsmIntegration(item.provider, {
        enabled: item.enabled,
        webhook_url: item.webhook_url,
        project_or_queue: item.project_or_queue,
      });
      setItsmList((prev) =>
        prev.map((x) => (x.provider === updated.provider ? updated : x))
      );
      notify(`Saved ${ITSM_LABELS[item.provider]} configuration.`, "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to save connector.", "error");
    } finally {
      setSavingId(null);
    }
  }

  async function handleTestItsm(provider: ITSMIntegration["provider"]) {
    setTestingProvider(provider);
    try {
      const updated = await apiClient.testItsmIntegration(provider);
      setItsmList((prev) =>
        prev.map((x) => (x.provider === updated.provider ? updated : x))
      );
      notify(updated.last_sync_detail || "ITSM handshake completed.", "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "ITSM test failed.", "error");
    } finally {
      setTestingProvider(null);
    }
  }

  return (
    <AdminShell section="Settings">
      <PageHeader
        title="Settings"
        description="Configure P1–P4 SLA policies and Enterprise ITSM / Microsoft 365 connectors."
      />

      {loading ? (
        <LoadingState label="Loading settings..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadPolicies} />
      ) : (
        <div className="space-y-8">
          <section className="space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">
              SLA Response &amp; Resolution Policies
            </h2>
            {policies.map((p) => (
              <div
                key={p.id}
                className="rounded-lg border border-slate-200 bg-white p-4 grid gap-4 sm:grid-cols-6 sm:items-end"
              >
                <div>
                  <p className="text-xs text-slate-500 mb-1">Priority</p>
                  <PriorityBadge priority={p.priority} />
                </div>

                <div>
                  <label
                    htmlFor={`resp-${p.priority}`}
                    className="block text-xs text-slate-600 mb-1"
                  >
                    First Response (min)
                  </label>
                  <input
                    id={`resp-${p.priority}`}
                    type="number"
                    min={5}
                    value={p.first_response_minutes}
                    onChange={(e) =>
                      updateLocal(p.id, {
                        first_response_minutes: Number(e.target.value),
                      })
                    }
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
                  />
                </div>

                <div>
                  <label
                    htmlFor={`res-${p.priority}`}
                    className="block text-xs text-slate-600 mb-1"
                  >
                    Resolution (min)
                  </label>
                  <input
                    id={`res-${p.priority}`}
                    type="number"
                    min={15}
                    value={p.resolution_minutes}
                    onChange={(e) =>
                      updateLocal(p.id, {
                        resolution_minutes: Number(e.target.value),
                      })
                    }
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
                  />
                </div>

                <div>
                  <label
                    htmlFor={`tz-${p.priority}`}
                    className="block text-xs text-slate-600 mb-1"
                  >
                    Timezone
                  </label>
                  <input
                    id={`tz-${p.priority}`}
                    type="text"
                    value={p.timezone_name}
                    onChange={(e) =>
                      updateLocal(p.id, { timezone_name: e.target.value })
                    }
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
                  />
                </div>

                <label className="inline-flex items-center gap-2 text-xs text-slate-700 pb-2">
                  <input
                    type="checkbox"
                    checked={p.business_hours_only}
                    onChange={(e) =>
                      updateLocal(p.id, { business_hours_only: e.target.checked })
                    }
                  />
                  Business hours
                </label>

                <div className="flex justify-end">
                  <button
                    type="button"
                    disabled={savingId === p.id}
                    onClick={() => handleSave(p)}
                    className="rounded-md bg-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                  >
                    {savingId === p.id ? "Saving..." : "Save"}
                  </button>
                </div>
              </div>
            ))}
          </section>

          <section
            aria-label="Enterprise ITSM & M365 Connectors"
            className="space-y-4"
          >
            <h2 className="text-sm font-semibold text-slate-900">
              Enterprise ITSM &amp; Microsoft 365 Connectors
            </h2>
            <div className="grid gap-4 md:grid-cols-3">
              {itsmList.map((item) => (
                <div
                  key={item.id}
                  className="rounded-lg border border-slate-200 bg-white p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">
                      {ITSM_LABELS[item.provider] ?? item.provider}
                    </h3>
                    <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {item.last_sync_status}
                    </span>
                  </div>

                  <label className="inline-flex items-center gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={item.enabled}
                      onChange={(e) =>
                        updateItsmLocal(item.provider, { enabled: e.target.checked })
                      }
                    />
                    Enable sync
                  </label>

                  <div>
                    <label
                      htmlFor={`itsm-url-${item.provider}`}
                      className="block text-xs text-slate-600 mb-1"
                    >
                      Webhook URL (optional for dry-run)
                    </label>
                    <input
                      id={`itsm-url-${item.provider}`}
                      type="url"
                      value={item.webhook_url}
                      onChange={(e) =>
                        updateItsmLocal(item.provider, { webhook_url: e.target.value })
                      }
                      placeholder="https://example.service-now.com/api/..."
                      className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor={`itsm-q-${item.provider}`}
                      className="block text-xs text-slate-600 mb-1"
                    >
                      Project / Queue
                    </label>
                    <input
                      id={`itsm-q-${item.provider}`}
                      type="text"
                      value={item.project_or_queue}
                      onChange={(e) =>
                        updateItsmLocal(item.provider, {
                          project_or_queue: e.target.value,
                        })
                      }
                      className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                  </div>

                  {item.last_sync_detail ? (
                    <p className="text-[11px] text-slate-600">
                      {item.last_sync_detail} (Syncs: {item.synced_count})
                    </p>
                  ) : null}

                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      disabled={savingId === item.id}
                      onClick={() => handleSaveItsm(item)}
                      className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      disabled={testingProvider === item.provider}
                      onClick={() => handleTestItsm(item.provider)}
                      className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {testingProvider === item.provider ? "Testing..." : "Test Sync"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </AdminShell>
  );
}
