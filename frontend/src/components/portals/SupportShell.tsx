"use client";

import {
  BookOpen,
  Clock,
  Inbox,
  TicketCheck,
  UserCircle,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RoleGuard } from "@/components/ui/RoleGuard";
import type { NavLinkItem } from "@/components/ui/Sidebar";

const SUPPORT_LINKS: NavLinkItem[] = [
  { href: "/support", label: "Work Queue", icon: Inbox },
  { href: "/support/assigned", label: "My Assigned Tickets", icon: TicketCheck },
  { href: "/support/knowledge", label: "Knowledge Base", icon: BookOpen },
  { href: "/support/sla", label: "SLA Overview", icon: Clock },
  { href: "/support/profile", label: "Profile", icon: UserCircle },
];

export function SupportShell({
  section,
  children,
}: {
  section: string;
  children: React.ReactNode;
}) {
  return (
    <RoleGuard allowedRoles={["support_agent", "admin"]}>
      <AppShell
        portalTitle="IT Support Portal"
        links={SUPPORT_LINKS}
        breadcrumbs={["IT Support Portal", section]}
      >
        {children}
      </AppShell>
    </RoleGuard>
  );
}
