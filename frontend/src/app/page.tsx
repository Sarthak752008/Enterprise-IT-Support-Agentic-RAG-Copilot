"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, ServerCrash, Shield } from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { getHomeRouteForRole, useAuth } from "@/lib/auth-context";
import type { HealthStatus } from "@/types/portal";

export default function HomePage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthChecked, setHealthChecked] = useState(false);

  useEffect(() => {
    if (!isLoading && user) {
      router.replace(getHomeRouteForRole(user.role));
    }
  }, [isLoading, user, router]);

  useEffect(() => {
    let active = true;
    apiClient
      .getHealth()
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch(() => {
        if (active) setHealth(null);
      })
      .finally(() => {
        if (active) setHealthChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col justify-center px-4 py-12">
      <div className="mx-auto w-full max-w-3xl space-y-6">
        <div className="rounded-lg border border-slate-200 bg-white p-8 shadow-sm">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-blue-600 text-white">
                <Shield className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-xl font-semibold text-slate-900">
                  Enterprise IT Support Agentic RAG Copilot
                </h1>
                <p className="mt-1 text-sm text-slate-600">
                  Internal IT service desk, private knowledge retrieval, and
                  governed ticket workflows.
                </p>
              </div>
            </div>

            <div className="shrink-0 text-xs">
              {!healthChecked ? (
                <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-500">
                  Checking API...
                </span>
              ) : health ? (
                <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  API Online ({health.milestone})
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 font-medium text-rose-700">
                  <ServerCrash className="h-3.5 w-3.5" />
                  API Offline
                </span>
              )}
            </div>
          </div>

          <div className="mt-6 border-t border-slate-100 pt-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <p className="text-sm text-slate-600">
              Sign in with your organization account to access your Employee,
              Support Agent, or Admin workspace.
            </p>
            <Link
              href="/login"
              className="inline-flex items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 shrink-0"
            >
              <span>Sign in</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
