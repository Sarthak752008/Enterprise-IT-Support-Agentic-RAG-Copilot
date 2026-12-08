"use client";

import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { TicketQueueView } from "@/components/TicketQueueView";

export default function EmployeeTicketsPage() {
  return (
    <EmployeeShell section="My Tickets">
      <TicketQueueView
        title="My Tickets"
        description="Your submitted IT support tickets and public updates."
        viewerRole="employee"
        allowCreate
      />
    </EmployeeShell>
  );
}
