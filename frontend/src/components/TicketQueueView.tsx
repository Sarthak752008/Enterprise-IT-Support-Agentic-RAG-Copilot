"use client";

import { useEffect, useState } from "react";
import { Plus, Search, X } from "lucide-react";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { FormField } from "@/components/ui/FormField";
import { TicketDetailDrawer } from "@/components/TicketDetailDrawer";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { Ticket, TicketPriority, UserRole } from "@/types/portal";

export function TicketQueueView({
  title,
  description,
  viewerRole,
  assignedToMe = false,
  allowCreate = false,
}: {
  title: string;
  description: string;
  viewerRole: UserRole;
  assignedToMe?: boolean;
  allowCreate?: boolean;
}) {
  const { notify } = useToast();
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Create ticket modal
  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newCat, setNewCat] = useState("General IT");
  const [newPrio, setNewPrio] = useState<TicketPriority>("P3");
  const [creating, setCreating] = useState(false);

  function loadTickets(query = q, st = statusFilter, pr = priorityFilter) {
    setLoading(true);
    setError(null);
    apiClient
      .listTickets({
        q: query.trim() || undefined,
        status: st || undefined,
        priority: pr || undefined,
        assigned_to_me: assignedToMe,
        limit: 50,
      })
      .then((res) => {
        setTickets(res.items);
        setTotal(res.total);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.detail : "Failed to load tickets.")
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadTickets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assignedToMe]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!newTitle.trim() || !newDesc.trim()) return;
    setCreating(true);
    try {
      const created = await apiClient.createTicket({
        title: newTitle.trim(),
        description: newDesc.trim(),
        category: newCat,
        priority: newPrio,
      });
      notify(`Created ticket ${created.ticket_number}`, "success");
      setCreateOpen(false);
      setNewTitle("");
      setNewDesc("");
      loadTickets();
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to create ticket.", "error");
    } finally {
      setCreating(false);
    }
  }

  const columns: Column<Ticket>[] = [
    {
      key: "number",
      header: "Ticket",
      render: (row) => (
        <button
          type="button"
          onClick={() => setSelectedId(row.id)}
          className="text-left hover:underline"
        >
          <span className="font-mono text-xs font-semibold text-blue-700">
            {row.ticket_number}
          </span>
          <p className="font-medium text-slate-900">{row.title}</p>
        </button>
      ),
    },
    {
      key: "category",
      header: "Category",
      render: (row) => <span className="text-xs text-slate-600">{row.category}</span>,
    },
    {
      key: "priority",
      header: "Priority",
      render: (row) => <PriorityBadge priority={row.priority} />,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <StatusBadge
          label={row.status.replace(/_/g, " ")}
          variant={
            row.status === "RESOLVED"
              ? "resolved"
              : row.status === "CLOSED"
              ? "closed"
              : row.status === "WAITING_FOR_USER"
              ? "waiting"
              : "in_progress"
          }
        />
      ),
    },
    {
      key: "sla",
      header: "SLA",
      render: (row) => (
        <StatusBadge
          label={row.sla_status}
          variant={
            row.sla_status === "BREACHED" || row.sla_status === "ESCALATED"
              ? "failed"
              : row.sla_status === "AT_RISK"
              ? "waiting"
              : "active"
          }
        />
      ),
    },
    {
      key: "created",
      header: "Created",
      render: (row) => (
        <span className="text-xs text-slate-500">
          {new Date(row.created_at).toLocaleDateString()}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={title}
        description={`${description} (${total} total)`}
        actions={
          allowCreate ? (
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
            >
              <Plus className="h-4 w-4" />
              New Ticket
            </button>
          ) : null
        }
      />

      <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            aria-label="Search tickets"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              loadTickets(e.target.value, statusFilter, priorityFilter);
            }}
            placeholder="Search by IT-xxxxxx, title, or category..."
            className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900"
          />
        </div>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            loadTickets(q, e.target.value, priorityFilter);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
        >
          <option value="">All statuses</option>
          <option value="OPEN">OPEN</option>
          <option value="ASSIGNED">ASSIGNED</option>
          <option value="IN_PROGRESS">IN_PROGRESS</option>
          <option value="WAITING_FOR_USER">WAITING_FOR_USER</option>
          <option value="RESOLVED">RESOLVED</option>
          <option value="CLOSED">CLOSED</option>
        </select>
        <select
          aria-label="Filter by priority"
          value={priorityFilter}
          onChange={(e) => {
            setPriorityFilter(e.target.value);
            loadTickets(q, statusFilter, e.target.value);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
        >
          <option value="">All priorities</option>
          <option value="P1">P1</option>
          <option value="P2">P2</option>
          <option value="P3">P3</option>
          <option value="P4">P4</option>
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading tickets..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => loadTickets()} />
      ) : (
        <DataTable
          columns={columns}
          rows={tickets}
          rowKey={(r) => r.id}
          emptyTitle="No tickets found"
          emptyDescription="No tickets match the current filters."
        />
      )}

      <TicketDetailDrawer
        ticketId={selectedId}
        viewerRole={viewerRole}
        onClose={() => setSelectedId(null)}
        onUpdated={() => loadTickets()}
      />

      {createOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-6 shadow-lg">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-semibold text-slate-900">
                Create IT Support Ticket
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setCreateOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="mt-4 space-y-4">
              <FormField id="ticketTitle" label="Title">
                <input
                  id="ticketTitle"
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </FormField>
              <FormField id="ticketDesc" label="Description">
                <textarea
                  id="ticketDesc"
                  rows={3}
                  required
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField id="ticketCat" label="Category">
                  <select
                    id="ticketCat"
                    value={newCat}
                    onChange={(e) => setNewCat(e.target.value)}
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="Network & VPN">Network &amp; VPN</option>
                    <option value="Identity & MFA">Identity &amp; MFA</option>
                    <option value="Software">Software</option>
                    <option value="Hardware">Hardware</option>
                    <option value="Email">Email</option>
                    <option value="General IT">General IT</option>
                  </select>
                </FormField>
                <FormField id="ticketPrio" label="Priority">
                  <select
                    id="ticketPrio"
                    value={newPrio}
                    onChange={(e) => setNewPrio(e.target.value as TicketPriority)}
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="P1">P1 (Critical)</option>
                    <option value="P2">P2 (High)</option>
                    <option value="P3">P3 (Medium)</option>
                    <option value="P4">P4 (Low)</option>
                  </select>
                </FormField>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="rounded-md border border-slate-300 px-3.5 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {creating ? "Creating..." : "Create Ticket"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
