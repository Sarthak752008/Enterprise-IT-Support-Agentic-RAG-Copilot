"use client";

import { useState } from "react";
import { Sidebar, type NavLinkItem } from "@/components/ui/Sidebar";
import { Topbar } from "@/components/ui/Topbar";
import { useAuth } from "@/lib/auth-context";

interface AppShellProps {
  portalTitle: string;
  links: NavLinkItem[];
  breadcrumbs: string[];
  children: React.ReactNode;
}

export function AppShell({
  portalTitle,
  links,
  breadcrumbs,
  children,
}: AppShellProps) {
  const { user } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        portalTitle={portalTitle}
        organizationName={user?.organization.name ?? "Organization"}
        links={links}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          breadcrumbs={breadcrumbs}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-6xl space-y-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
