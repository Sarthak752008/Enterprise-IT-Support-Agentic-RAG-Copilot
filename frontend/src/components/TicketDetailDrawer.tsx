"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { TicketDetail, TicketPriority, TicketStatus, UserRole } from "@/types/portal";

export function TicketDetailDrawer({
  ticketId,
  viewerRole,
  onClose,
  onUpdated,
}: {
  ticketId: string | null;
  viewerRole: UserRole;
  onClose: () => void;
  onUpdated: () => void;
}) {
  const { notify } = useToast();
  const [detail, setDetail] = useState<TicketDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [commentBody, setCommentBody] = useState("");
  const [commentVis, setCommentVis] = useState<"public" | "internal">("public");
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isStaff = viewerRole === "support_agent" || viewerRole === "admin";

  function loadDetail(id: string) {
    setLoading(true);
    apiClient
      .getTicketDetail(id)
      .then(setDetail)
      .catch((err) => {
        notify(err instanceof ApiError ? err.detail : "Unable to load ticket.", "error");
        onClose();
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (ticketId) {
      loadDetail(ticketId);
    } else {
      setDetail(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticketId]);

  if (!ticketId) return null;

  async function handleComment(e: React.FormEvent) {
    e.preventDefault();
    if (!detail || !commentBody.trim()) return;
    setSubmitting(true);
    try {
      await apiClient.addTicketComment(
        detail.id,
        commentBody.trim(),
        isStaff ? commentVis : "public"
      );
      setCommentBody("");
      loadDetail(detail.id);
      onUpdated();
      notify("Comment added.", "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to add comment.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleClaim() {
    if (!detail) return;
    setSubmitting(true);
    try {
      await apiClient.claimTicket(detail.id);
      loadDetail(detail.id);
      onUpdated();
      notify("Ticket claimed.", "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to claim ticket.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatusChange(nextStatus: TicketStatus) {
    if (!detail) return;
    setSubmitting(true);
    try {
      await apiClient.updateTicket(detail.id, { status: nextStatus });
      loadDetail(detail.id);
      onUpdated();
      notify(`Status updated to ${nextStatus}`, "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Invalid status transition.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handlePriorityChange(nextPriority: TicketPriority) {
    if (!detail) return;
    setSubmitting(true);
    try {
      await apiClient.updateTicket(detail.id, { priority: nextPriority });
      loadDetail(detail.id);
      onUpdated();
      notify(`Priority updated to ${nextPriority}`, "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to update priority.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResolve(e: React.FormEvent) {
    e.preventDefault();
    if (!detail || !resolutionNotes.trim()) return;
    setSubmitting(true);
    try {
      await apiClient.resolveTicket(detail.id, resolutionNotes.trim());
      setResolutionNotes("");
      loadDetail(detail.id);
      onUpdated();
      notify("Ticket resolved & candidate KB resolution logged.", "success");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to resolve ticket.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReopen() {
    if (!detail) return;
    setSubmitting(true);
    try {
      await apiClient.reopenTicket(detail.id);
      loadDetail(detail.id);
      onUpdated();
      notify("Ticket reopened.", "info");
    } catch (err) {
      notify(err instanceof ApiError ? err.detail : "Failed to reopen ticket.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-slate-900/35"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ticket-drawer-title"
    >
      <div className="h-full w-full max-w-xl overflow-y-auto border-l border-slate-200 bg-white p-6 shadow-xl space-y-5">
        {loading || !detail ? (
          <LoadingState label="Loading ticket details..." />
        ) : (
          <>
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-blue-700">
                    {detail.ticket_number}
                  </span>
                  <PriorityBadge priority={detail.priority} />
                  <StatusBadge
                    label={detail.status.replace(/_/g, " ")}
                    variant={
                      detail.status === "RESOLVED"
                        ? "resolved"
                        : detail.status === "CLOSED"
                        ? "closed"
                        : detail.status === "WAITING_FOR_USER"
                        ? "waiting"
                        : "in_progress"
                    }
                  />
                </div>
                <h2
                  id="ticket-drawer-title"
                  className="mt-1.5 text-base font-semibold text-slate-900"
                >
                  {detail.title}
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Category: {detail.category} · SLA:{" "}
                  <span className="font-mono font-semibold">{detail.sla_status}</span>
                  {detail.resolution_due_at
                    ? ` · Due ${new Date(detail.resolution_due_at).toLocaleString()}`
                    : ""}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close ticket drawer"
                onClick={onClose}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-800 whitespace-pre-line">
              {detail.description}
            </div>

            {detail.resolution_notes ? (
              <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                <strong>Resolution Notes:</strong> {detail.resolution_notes}
              </div>
            ) : null}

            {/* Staff Controls */}
            {isStaff ? (
              <div className="rounded-md border border-slate-200 p-3.5 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleClaim}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Claim Ticket
                  </button>

                  <select
                    aria-label="Update ticket status"
                    value={detail.status}
                    disabled={submitting}
                    onChange={(e) => handleStatusChange(e.target.value as TicketStatus)}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
                  >
                    <option value="OPEN">OPEN</option>
                    <option value="ASSIGNED">ASSIGNED</option>
                    <option value="IN_PROGRESS">IN_PROGRESS</option>
                    <option value="WAITING_FOR_USER">WAITING_FOR_USER</option>
                    <option value="RESOLVED">RESOLVED</option>
                    <option value="CLOSED">CLOSED</option>
                  </select>

                  <select
                    aria-label="Update ticket priority"
                    value={detail.priority}
                    disabled={submitting}
                    onChange={(e) => handlePriorityChange(e.target.value as TicketPriority)}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-800"
                  >
                    <option value="P1">P1</option>
                    <option value="P2">P2</option>
                    <option value="P3">P3</option>
                    <option value="P4">P4</option>
                  </select>
                </div>

                {detail.status !== "RESOLVED" && detail.status !== "CLOSED" ? (
                  <form onSubmit={handleResolve} className="space-y-2 border-t border-slate-100 pt-3">
                    <label className="block text-xs font-medium text-slate-700">
                      Resolve Ticket (creates candidate Verified Resolution for KB)
                    </label>
                    <textarea
                      rows={2}
                      value={resolutionNotes}
                      onChange={(e) => setResolutionNotes(e.target.value)}
                      placeholder="Document root cause and verified fix..."
                      className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900"
                    />
                    <button
                      type="submit"
                      disabled={submitting || !resolutionNotes.trim()}
                      className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Mark Resolved
                    </button>
                  </form>
                ) : null}
              </div>
            ) : detail.status === "RESOLVED" || detail.status === "CLOSED" ? (
              <button
                type="button"
                disabled={submitting}
                onClick={handleReopen}
                className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Reopen Ticket
              </button>
            ) : null}

            {/* Comments */}
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Comments ({detail.comments.length})
              </h3>
              <div className="space-y-2">
                {detail.comments.map((c) => (
                  <div
                    key={c.id}
                    className={`rounded-md border p-3 text-xs ${
                      c.visibility === "internal"
                        ? "border-amber-200 bg-amber-50 text-amber-950"
                        : "border-slate-200 bg-white text-slate-800"
                    }`}
                  >
                    <div className="flex justify-between text-[11px] text-slate-500 mb-1">
                      <span className="font-mono uppercase">{c.visibility}</span>
                      <span>{new Date(c.created_at).toLocaleString()}</span>
                    </div>
                    <p className="whitespace-pre-line">{c.body}</p>
                  </div>
                ))}
              </div>

              <form onSubmit={handleComment} className="space-y-2">
                {isStaff ? (
                  <div className="flex items-center gap-3 text-xs">
                    <label className="inline-flex items-center gap-1">
                      <input
                        type="radio"
                        name="vis"
                        checked={commentVis === "public"}
                        onChange={() => setCommentVis("public")}
                      />
                      Public Reply
                    </label>
                    <label className="inline-flex items-center gap-1">
                      <input
                        type="radio"
                        name="vis"
                        checked={commentVis === "internal"}
                        onChange={() => setCommentVis("internal")}
                      />
                      Internal Note
                    </label>
                  </div>
                ) : null}
                <textarea
                  rows={2}
                  value={commentBody}
                  onChange={(e) => setCommentBody(e.target.value)}
                  placeholder="Write a reply..."
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs text-slate-900"
                />
                <button
                  type="submit"
                  disabled={submitting || !commentBody.trim()}
                  className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  Post Comment
                </button>
              </form>
            </div>

            {/* Event Timeline */}
            <div className="space-y-2 border-t border-slate-100 pt-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Audit Timeline ({detail.events.length})
              </h3>
              <ul className="space-y-1.5 text-xs text-slate-600">
                {detail.events.map((ev) => (
                  <li key={ev.id} className="flex justify-between gap-2">
                    <span>
                      <span className="font-mono text-slate-800">{ev.event_type}</span>
                      {ev.new_value ? ` → ${ev.new_value}` : ""}
                    </span>
                    <span className="text-slate-600 shrink-0">
                      {new Date(ev.created_at).toLocaleTimeString()}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
