"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { BookOpen, MessageSquare, Ticket } from "lucide-react";
import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { ApiError, apiClient } from "@/lib/api-client";
import type { RolePortalSummary, TicketSummary } from "@/types/portal";

export default function EmployeeOverviewPage() {
  const [summary, setSummary] = useState<RolePortalSummary | null>(null);
  const [ticketSummary, setTicketSummary] = useState<TicketSummary | null>(null);
  const [convCount, setConvCount] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function loadOverview() {
    setLoading(true);
    setError(null);
    Promise.all([
      apiClient.getPortalSummary("employee-summary"),
      apiClient.getTicketsSummary(),
      apiClient.listConversations(),
    ])
      .then(([portal, tSum, convs]) => {
        setSummary(portal);
        setTicketSummary(tSum);
        setConvCount(convs.length);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.detail : "Unable to load overview.");
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadOverview();
  }, []);

  return (
    <EmployeeShell section="Overview">
      <PageHeader
        title="Overview"
        description="Your IT self-service home: get instant AI answers, browse IT guides, or track your support tickets."
        actions={
          <Link
            href="/employee/support"
            className="rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Open AI Support
          </Link>
        }
      />

      {loading ? (
        <LoadingState label="Loading workspace..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadOverview} />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Organization
              </p>
              <p className="mt-1 text-base font-semibold text-slate-900">
                {summary?.organization_name}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                My Active Tickets
              </p>
              <p className="mt-1 text-base font-semibold text-slate-900">
                {(ticketSummary?.open_tickets ?? 0) +
                  (ticketSummary?.in_progress_tickets ?? 0)}
              </p>
              <p className="text-xs text-slate-600">
                {ticketSummary?.total_tickets ?? 0} total submitted
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600">
                Saved Conversations
              </p>
              <p className="mt-1 text-base font-semibold text-slate-900">
                {convCount}
              </p>
              <p className="text-xs text-slate-600">AI support chat threads</p>
            </div>
          </div>

          {ticketSummary && ticketSummary.total_tickets === 0 ? (
            <EmptyState
              icon={Ticket}
              title="No IT tickets yet"
              description="Ask the AI Support Assistant or open My Tickets to submit a support request."
            />
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <Link
              href="/employee/knowledge"
              className="flex items-start gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-blue-300"
            >
              <BookOpen className="mt-0.5 h-5 w-5 text-blue-600 shrink-0" />
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  Knowledge Base
                </p>
                <p className="mt-0.5 text-xs text-slate-600">
                  Browse and search step-by-step IT guides, VPN setup, and security policies.
                </p>
              </div>
            </Link>
            <Link
              href="/employee/support"
              className="flex items-start gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-blue-300"
            >
              <MessageSquare className="mt-0.5 h-5 w-5 text-blue-600 shrink-0" />
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  AI Support Assistant
                </p>
                <p className="mt-0.5 text-xs text-slate-600">
                  Chat with the AI Copilot for instant IT help or escalate to a support ticket.
                </p>
              </div>
            </Link>
          </div>
        </div>
      )}
    </EmployeeShell>
  );
}
