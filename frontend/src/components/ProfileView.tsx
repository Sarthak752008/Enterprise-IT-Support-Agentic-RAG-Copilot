"use client";

import { useAuth } from "@/lib/auth-context";
import { PageHeader } from "@/components/ui/PageHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";

export function ProfileView() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profile"
        description="Authenticated account details and organization membership."
      />

      <div className="rounded-lg border border-slate-200 bg-white divide-y divide-slate-100">
        <div className="grid grid-cols-1 gap-1 px-5 py-3.5 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Full Name</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2">{user.full_name}</dd>
        </div>
        <div className="grid grid-cols-1 gap-1 px-5 py-3.5 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Email</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2">{user.email}</dd>
        </div>
        <div className="grid grid-cols-1 gap-1 px-5 py-3.5 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Role</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2 font-mono">
            {user.role}
          </dd>
        </div>
        <div className="grid grid-cols-1 gap-1 px-5 py-3.5 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Organization</dt>
          <dd className="text-sm text-slate-900 sm:col-span-2">
            {user.organization.name}
          </dd>
        </div>
        <div className="grid grid-cols-1 gap-1 px-5 py-3.5 sm:grid-cols-3">
          <dt className="text-sm font-medium text-slate-500">Account Status</dt>
          <dd className="sm:col-span-2">
            <StatusBadge
              label={user.is_active ? "Active" : "Inactive"}
              variant={user.is_active ? "active" : "inactive"}
            />
          </dd>
        </div>
      </div>
    </div>
  );
}
