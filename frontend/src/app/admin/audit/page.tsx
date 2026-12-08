"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type { AuditLogItem } from "@/types/portal";

export default function AdminAuditPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function loadLogs(action = actionFilter) {
    setLoading(true);
    setError(null);
    apiClient
      .listAuditLogs({ action: action || undefined, limit: 50 })
      .then((res) => {
        setLogs(res.items);
        setTotal(res.total);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Unable to load audit logs.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadLogs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const columns: Column<AuditLogItem>[] = [
    {
      key: "time",
      header: "Timestamp",
      render: (row) => (
        <span className="text-xs text-slate-500">
          {new Date(row.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "action",
      header: "Action",
      render: (row) => (
        <span className="font-mono text-xs font-medium text-slate-900">
          {row.action}
        </span>
      ),
    },
    {
      key: "actor",
      header: "Actor",
      render: (row) => (
        <span className="text-xs text-slate-700">
          {row.actor_email ?? row.actor_id ?? "system"}
        </span>
      ),
    },
    {
      key: "resource",
      header: "Resource",
      render: (row) => (
        <span className="font-mono text-xs text-slate-600">
          {row.resource_type}
          {row.resource_id ? `:${row.resource_id.slice(0, 8)}` : ""}
        </span>
      ),
    },
    {
      key: "outcome",
      header: "Outcome",
      render: (row) => (
        <StatusBadge
          label={row.outcome}
          variant={row.outcome === "success" ? "active" : "failed"}
        />
      ),
    },
  ];

  return (
    <AdminShell section="Audit Logs">
      <PageHeader
        title="Audit Logs"
        description={`Security and operational audit trail (${total} events).`}
        actions={
          <select
            aria-label="Filter by audit action"
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              loadLogs(e.target.value);
            }}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
          >
            <option value="">All actions</option>
            <option value="auth.login_success">auth.login_success</option>
            <option value="auth.login_failed">auth.login_failed</option>
            <option value="document.uploaded">document.uploaded</option>
            <option value="document.archived">document.archived</option>
            <option value="user.updated">user.updated</option>
            <option value="ticket.created">ticket.created</option>
            <option value="sla_policy.updated">sla_policy.updated</option>
          </select>
        }
      />

      {loading ? (
        <LoadingState label="Loading audit logs..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => loadLogs()} />
      ) : (
        <DataTable
          columns={columns}
          rows={logs}
          rowKey={(r) => r.id}
          emptyTitle="No audit events recorded"
          emptyDescription="Security and operational actions will appear here."
        />
      )}
    </AdminShell>
  );
}
