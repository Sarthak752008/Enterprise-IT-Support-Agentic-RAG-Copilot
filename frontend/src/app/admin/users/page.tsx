"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/portals/AdminShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { User, UserRole } from "@/types/portal";

interface PendingAction {
  user: User;
  nextRole?: UserRole;
  nextActive?: boolean;
  title: string;
  description: string;
  destructive?: boolean;
}

export default function AdminUsersPage() {
  const { user: currentUser } = useAuth();
  const { notify } = useToast();

  const [users, setUsers] = useState<User[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function loadUsers() {
    setLoading(true);
    setError(null);
    apiClient
      .listUsers(50, 0)
      .then((res) => {
        setUsers(res.items);
        setTotal(res.total);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.detail : "Unable to load users.");
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function executePendingAction() {
    if (!pendingAction) return;
    setSubmitting(true);
    try {
      const updated = await apiClient.updateUser(pendingAction.user.id, {
        role: pendingAction.nextRole,
        is_active: pendingAction.nextActive,
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      notify(`Updated ${updated.full_name}`, "success");
      setPendingAction(null);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Failed to update user.",
        "error"
      );
    } finally {
      setSubmitting(false);
    }
  }

  const columns: Column<User>[] = [
    {
      key: "name",
      header: "Name",
      render: (row) => (
        <div>
          <p className="font-medium text-slate-900">{row.full_name}</p>
          <p className="text-xs text-slate-500">{row.email}</p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (row) => (
        <select
          aria-label={`Role for ${row.full_name}`}
          value={row.role}
          disabled={row.id === currentUser?.id}
          onChange={(e) => {
            const nextRole = e.target.value as UserRole;
            setPendingAction({
              user: row,
              nextRole,
              title: "Confirm role change",
              description: `Change ${row.full_name}'s role from ${row.role} to ${nextRole}?`,
            });
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 disabled:bg-slate-100 disabled:text-slate-500"
        >
          <option value="employee">employee</option>
          <option value="support_agent">support_agent</option>
          <option value="admin">admin</option>
        </select>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <StatusBadge
          label={row.is_active ? "Active" : "Inactive"}
          variant={row.is_active ? "active" : "inactive"}
        />
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) =>
        row.id === currentUser?.id ? (
          <span className="text-xs text-slate-600">Current session</span>
        ) : (
          <button
            type="button"
            onClick={() =>
              setPendingAction({
                user: row,
                nextActive: !row.is_active,
                title: row.is_active ? "Deactivate user" : "Reactivate user",
                description: row.is_active
                  ? `Deactivate ${row.full_name}? They will no longer be able to sign in.`
                  : `Reactivate ${row.full_name}'s account?`,
                destructive: row.is_active,
              })
            }
            className="text-xs font-medium text-blue-600 hover:underline"
          >
            {row.is_active ? "Deactivate" : "Reactivate"}
          </button>
        ),
    },
  ];

  return (
    <AdminShell section="Users & Roles">
      <PageHeader
        title="Users & Roles"
        description={`Manage team accounts, assign roles (Employee, Support Agent, Admin), and activate or deactivate users (${total} total).`}
      />

      {loading ? (
        <LoadingState label="Loading organization users..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadUsers} />
      ) : (
        <DataTable
          columns={columns}
          rows={users}
          rowKey={(row) => row.id}
          emptyTitle="No users in organization"
          emptyDescription="Seed or register users to manage them here."
        />
      )}

      <ConfirmDialog
        open={pendingAction !== null}
        title={pendingAction?.title ?? ""}
        description={pendingAction?.description ?? ""}
        destructive={pendingAction?.destructive}
        isSubmitting={submitting}
        onConfirm={executePendingAction}
        onCancel={() => setPendingAction(null)}
      />
    </AdminShell>
  );
}
