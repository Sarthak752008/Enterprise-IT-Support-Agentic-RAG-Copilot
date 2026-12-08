"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { MessageSquarePlus, Trash2 } from "lucide-react";
import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { PageHeader } from "@/components/ui/PageHeader";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { Conversation } from "@/types/portal";

export default function EmployeeConversationsPage() {
  const { notify } = useToast();
  const [items, setItems] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null);
  const [deleteAllOpen, setDeleteAllOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  function load() {
    setLoading(true);
    setError(null);
    apiClient
      .listConversations()
      .then(setItems)
      .catch((err) =>
        setError(
          err instanceof ApiError ? err.detail : "Unable to load conversations."
        )
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  async function confirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await apiClient.deleteConversation(deleteTarget.id);
      setItems((prev) => prev.filter((c) => c.id !== deleteTarget.id));
      notify("Conversation deleted.", "success");
      setDeleteTarget(null);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to delete conversation.",
        "error"
      );
    } finally {
      setDeleting(false);
    }
  }

  async function confirmDeleteAll() {
    setDeleting(true);
    try {
      await apiClient.deleteAllConversations();
      setItems([]);
      notify("All conversations deleted.", "success");
      setDeleteAllOpen(false);
    } catch (err) {
      notify(
        err instanceof ApiError
          ? err.detail
          : "Unable to delete all conversations.",
        "error"
      );
    } finally {
      setDeleting(false);
    }
  }

  const columns: Column<Conversation>[] = [
    {
      key: "title",
      header: "Conversation",
      render: (row) => (
        <span className="font-medium text-slate-900">{row.title}</span>
      ),
    },
    {
      key: "updated",
      header: "Last Updated",
      render: (row) => (
        <span className="text-xs text-slate-600">
          {new Date(row.updated_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "action",
      header: "Actions",
      render: (row) => (
        <div className="flex items-center gap-3">
          <Link
            href={`/employee/support?conv=${row.id}`}
            className="text-xs font-medium text-blue-600 hover:underline"
          >
            Open Chat
          </Link>
          <button
            type="button"
            onClick={() => setDeleteTarget(row)}
            className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:underline"
            aria-label={`Delete conversation ${row.title}`}
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </button>
        </div>
      ),
    },
  ];

  return (
    <EmployeeShell section="My Conversations">
      <PageHeader
        title="My Conversations"
        description="View, reopen, or delete your past AI IT support chats."
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={items.length === 0}
              onClick={() => setDeleteAllOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-white px-3 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" />
              Delete All Chats
            </button>
            <Link
              href="/employee/support"
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
            >
              <MessageSquarePlus className="h-4 w-4" />
              New Chat
            </Link>
          </div>
        }
      />
      {loading ? (
        <LoadingState label="Loading conversations..." />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : (
        <DataTable
          columns={columns}
          rows={items}
          rowKey={(r) => r.id}
          emptyTitle="No conversations yet"
          emptyDescription="Start a session in AI Support to see your conversation history here."
        />
      )}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Conversation?"
        description={
          deleteTarget
            ? `This will permanently delete "${deleteTarget.title}" and all its messages. Any tickets already submitted will remain in My Tickets.`
            : ""
        }
        confirmLabel="Delete Chat"
        destructive
        isSubmitting={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
      <ConfirmDialog
        open={deleteAllOpen}
        title="Delete All Conversations?"
        description="This will permanently delete all your saved AI support chats. Any tickets already submitted will remain in My Tickets."
        confirmLabel="Delete All Chats"
        destructive
        isSubmitting={deleting}
        onConfirm={confirmDeleteAll}
        onCancel={() => setDeleteAllOpen(false)}
      />
    </EmployeeShell>
  );
}
