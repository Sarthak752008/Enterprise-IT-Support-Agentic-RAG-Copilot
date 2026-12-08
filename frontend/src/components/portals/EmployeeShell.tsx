"use client";

import {
  BookOpen,
  History,
  LayoutDashboard,
  MessageSquare,
  Ticket,
  UserCircle,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RoleGuard } from "@/components/ui/RoleGuard";
import type { NavLinkItem } from "@/components/ui/Sidebar";

const EMPLOYEE_LINKS: NavLinkItem[] = [
  { href: "/employee", label: "Overview", icon: LayoutDashboard },
  { href: "/employee/support", label: "AI Support", icon: MessageSquare },
  { href: "/employee/tickets", label: "My Tickets", icon: Ticket },
  { href: "/employee/knowledge", label: "Knowledge Base", icon: BookOpen },
  { href: "/employee/conversations", label: "My Conversations", icon: History },
  { href: "/employee/profile", label: "Profile", icon: UserCircle },
];

export function EmployeeShell({
  section,
  children,
}: {
  section: string;
  children: React.ReactNode;
}) {
  return (
    <RoleGuard allowedRoles={["employee", "support_agent", "admin"]}>
      <AppShell
        portalTitle="Employee Portal"
        links={EMPLOYEE_LINKS}
        breadcrumbs={["Employee Portal", section]}
      >
        {children}
      </AppShell>
    </RoleGuard>
  );
}
