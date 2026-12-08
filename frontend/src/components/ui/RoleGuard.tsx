"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ShieldAlert } from "lucide-react";
import { getHomeRouteForRole, useAuth } from "@/lib/auth-context";
import { LoadingState } from "@/components/ui/LoadingState";
import type { UserRole } from "@/types/portal";

interface RoleGuardProps {
  allowedRoles: UserRole[];
  children: React.ReactNode;
}

export function RoleGuard({ allowedRoles, children }: RoleGuardProps) {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, user, router]);

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 p-6 flex items-center justify-center">
        <div className="w-full max-w-md">
          <LoadingState label="Verifying your session..." />
        </div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  if (!allowedRoles.includes(user.role)) {
    const homeRoute = getHomeRouteForRole(user.role);
    return (
      <div className="min-h-screen bg-slate-50 p-6 flex items-center justify-center">
        <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 text-center shadow-sm">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-rose-50 text-rose-600">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <h1 className="mt-3 text-base font-semibold text-slate-900">
            Access Restricted
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Your account role ({user.role.replace("_", " ")}) does not have
            permission to view this portal.
          </p>
          <Link
            href={homeRoute}
            className="mt-4 inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Go to Your Portal
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
