"use client";

import {
  BarChart3,
  BookOpen,
  FileText,
  LayoutDashboard,
  Settings,
  Ticket,
  Users,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RoleGuard } from "@/components/ui/RoleGuard";
import type { NavLinkItem } from "@/components/ui/Sidebar";

const ADMIN_LINKS: NavLinkItem[] = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/tickets", label: "Ticket Management", icon: Ticket },
  { href: "/admin/knowledge", label: "Knowledge Base", icon: BookOpen },
  { href: "/admin/users", label: "Users & Roles", icon: Users },
  { href: "/admin/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/admin/audit", label: "Audit Logs", icon: FileText },
  { href: "/admin/settings", label: "Settings", icon: Settings },
];

export function AdminShell({
  section,
  children,
}: {
  section: string;
  children: React.ReactNode;
}) {
  return (
    <RoleGuard allowedRoles={["admin"]}>
      <AppShell
        portalTitle="Admin Portal"
        links={ADMIN_LINKS}
        breadcrumbs={["Admin Portal", section]}
      >
        {children}
      </AppShell>
    </RoleGuard>
  );
}
