"use client";

import { SupportShell } from "@/components/portals/SupportShell";
import { TicketQueueView } from "@/components/TicketQueueView";

export default function SupportQueuePage() {
  return (
    <SupportShell section="Work Queue">
      <TicketQueueView
        title="Work Queue"
        description="View incoming employee IT tickets, claim them to your queue, reply, and resolve issues."
        viewerRole="support_agent"
      />
    </SupportShell>
  );
}
