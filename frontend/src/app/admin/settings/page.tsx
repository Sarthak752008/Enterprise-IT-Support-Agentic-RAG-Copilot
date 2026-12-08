"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { SLAPolicy } from "@/types/portal";

export default function AdminSettingsPage() {
  const { notify } = useToast();
  const [policies, setPolicies] = useState<SLAPolicy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);

  function loadPolicies() {
    setLoading(true);
    setError(null);
    apiClient
      .listSlaPolicies()
      .then(setPolicies)
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load SLA policies.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadPolicies();
  }, []);

  function updateLocal(id: string, patch: Partial<SLAPolicy>) {
    setPolicies((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)));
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

  return (
    <AdminShell section="Settings">
      <PageHeader
        title="Settings"
        description="Configure P1–P4 SLA response and resolution policies."
      />

      {loading ? (
        <LoadingState label="Loading SLA policies..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadPolicies} />
      ) : (
        <div className="space-y-4">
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
        </div>
      )}
    </AdminShell>
  );
}
