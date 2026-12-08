"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, LogOut, Menu } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useToast } from "@/components/ui/Toast";

interface TopbarProps {
  breadcrumbs: string[];
  onOpenMobileMenu: () => void;
}

export function Topbar({ breadcrumbs, onOpenMobileMenu }: TopbarProps) {
  const { user, logout } = useAuth();
  const { notify } = useToast();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);

  async function handleLogout() {
    setMenuOpen(false);
    await logout();
    notify("Signed out successfully.", "info");
    router.replace("/login");
  }

  return (
    <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          aria-label="Open navigation menu"
          onClick={onOpenMobileMenu}
          className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-sm text-slate-500 truncate">
          {breadcrumbs.map((crumb, idx) => (
            <span key={crumb} className="flex items-center gap-1.5 truncate">
              {idx > 0 ? <span className="text-slate-300">/</span> : null}
              <span
                className={
                  idx === breadcrumbs.length - 1
                    ? "font-medium text-slate-900 truncate"
                    : "truncate"
                }
              >
                {crumb}
              </span>
            </span>
          ))}
        </nav>
      </div>

      {user ? (
        <div className="relative">
          <button
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-expanded={menuOpen}
            className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
          >
            <span className="hidden sm:inline font-medium text-slate-900">
              {user.full_name}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
              {user.role === "admin"
                ? "Administrator"
                : user.role === "support_agent"
                ? "IT Support Agent"
                : "Employee"}
            </span>
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          </button>

          {menuOpen ? (
            <div className="absolute right-0 mt-1.5 w-60 rounded-lg border border-slate-200 bg-white py-1.5 shadow-lg z-30">
              <div className="border-b border-slate-100 px-3.5 py-2">
                <p className="text-xs font-semibold text-slate-900 truncate">
                  {user.full_name}
                </p>
                <p className="text-xs text-slate-500 truncate">{user.email}</p>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center gap-2 px-3.5 py-2 text-left text-sm text-rose-700 hover:bg-rose-50"
              >
                <LogOut className="h-4 w-4" />
                <span>Sign out</span>
              </button>
            </div>
          ) : null}
        </div>
      ) : null}
    </header>
  );
}
