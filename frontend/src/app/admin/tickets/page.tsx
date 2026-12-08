"use client";

import { AdminShell } from "@/components/portals/AdminShell";
import { TicketQueueView } from "@/components/TicketQueueView";

export default function AdminTicketsPage() {
  return (
    <AdminShell section="Ticket Management">
      <TicketQueueView
        title="Ticket Management"
        description="Organization-wide ticket oversight and SLA tracking."
        viewerRole="admin"
      />
    </AdminShell>
  );
}
