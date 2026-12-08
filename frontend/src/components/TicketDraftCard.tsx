"use client";

import { useState } from "react";
import Link from "next/link";
import { CheckCircle2, XCircle } from "lucide-react";
import { PriorityBadge } from "@/components/ui/PriorityBadge";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { Ticket, TicketDraft, TicketPriority } from "@/types/portal";

export function TicketDraftCard({
  messageId,
  conversationId,
  sourceUsed,
  draft,
}: {
  messageId: string;
  conversationId: string;
  sourceUsed: string | null;
  draft: TicketDraft;
}) {
  const { notify } = useToast();
  const [title, setTitle] = useState(draft.title);
  const [description, setDescription] = useState(draft.description);
  const [priority, setPriority] = useState<TicketPriority>(
    draft.suggested_priority
  );
  const [submitting, setSubmitting] = useState(false);
  const [createdTicket, setCreatedTicket] = useState<Ticket | null>(null);
  const [rejected, setRejected] = useState(false);

  async function submitDecision(decision: "confirmed" | "rejected") {
    setSubmitting(true);
    try {
      const res = await apiClient.confirmTicketDraft({
        idempotency_key: `msg-${messageId}`,
        decision,
        title: title.trim() || draft.title,
        description: description.trim() || draft.description,
        category: draft.category,
        priority,
        conversation_id: conversationId,
        message_id: messageId,
        source_used: sourceUsed ?? undefined,
      });
      if (res.decision === "confirmed" && res.ticket) {
        setCreatedTicket(res.ticket);
        notify(`Ticket ${res.ticket.ticket_number} created.`, "success");
      } else {
        setRejected(true);
        notify("Ticket draft dismissed.", "info");
      }
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to process ticket draft.",
        "error"
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (createdTicket) {
    return (
      <div className="mt-3 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 space-y-1">
        <div className="flex items-center gap-1.5 font-semibold">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <span>Ticket Created: {createdTicket.ticket_number}</span>
        </div>
        <p>
          Status: <span className="font-mono">{createdTicket.status}</span> ·
          Priority: <span className="font-mono">{createdTicket.priority}</span>
        </p>
        <Link
          href="/employee/tickets"
          className="inline-block font-medium text-blue-700 hover:underline"
        >
          View in My Tickets →
        </Link>
      </div>
    );
  }

  if (rejected) {
    return (
      <div className="mt-3 rounded-md border border-slate-200 bg-white p-3 text-xs text-slate-500 flex items-center gap-1.5">
        <XCircle className="h-4 w-4 text-slate-400" />
        <span>Ticket draft rejected. Continue troubleshooting in chat.</span>
      </div>
    );
  }

  return (
    <div className="mt-3 rounded-md border border-slate-200 bg-white p-3.5 space-y-2.5 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-slate-900">
          Ticket Draft — Confirmation Required
        </span>
        <PriorityBadge priority={priority} />
      </div>

      <div className="space-y-2">
        <div>
          <label className="block text-[11px] font-medium text-slate-500">
            Summary
          </label>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="mt-0.5 w-full rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-900"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-500">
            Description
          </label>
          <textarea
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="mt-0.5 w-full rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-900"
          />
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-600">
            Category: <strong>{draft.category}</strong>
          </span>
          <select
            aria-label="Draft priority"
            value={priority}
            onChange={(e) => setPriority(e.target.value as TicketPriority)}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
          >
            <option value="P1">P1 (Critical)</option>
            <option value="P2">P2 (High)</option>
            <option value="P3">P3 (Medium)</option>
            <option value="P4">P4 (Low)</option>
          </select>
        </div>
      </div>

      <div className="flex items-center justify-end gap-2 pt-1">
        <button
          type="button"
          disabled={submitting}
          onClick={() => submitDecision("rejected")}
          className="rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Reject Draft
        </button>
        <button
          type="button"
          disabled={submitting}
          onClick={() => submitDecision("confirmed")}
          className="rounded bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {submitting ? "Creating..." : "Confirm & Create Ticket"}
        </button>
      </div>
    </div>
  );
}
