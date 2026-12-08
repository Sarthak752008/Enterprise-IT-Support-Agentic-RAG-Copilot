"use client";

import { SupportShell } from "@/components/portals/SupportShell";
import { TicketQueueView } from "@/components/TicketQueueView";

export default function SupportAssignedPage() {
  return (
    <SupportShell section="My Assigned Tickets">
      <TicketQueueView
        title="My Assigned Tickets"
        description="Tickets assigned to you for troubleshooting and resolution."
        viewerRole="support_agent"
        assignedToMe
      />
    </SupportShell>
  );
}
