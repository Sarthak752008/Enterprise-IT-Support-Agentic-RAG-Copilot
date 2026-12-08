"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, Loader2, Shield } from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import { getHomeRouteForRole, useAuth } from "@/lib/auth-context";
import { FormField } from "@/components/ui/FormField";
import { useToast } from "@/components/ui/Toast";

type AuthMode = "login" | "register";

export default function LoginPage() {
  const { user, isLoading, login, register } = useAuth();
  const { notify } = useToast();
  const router = useRouter();

  const [mode, setMode] = useState<AuthMode>("login");
  const [allowRegistration, setAllowRegistration] = useState(false);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isLoading && user) {
      router.replace(getHomeRouteForRole(user.role));
    }
  }, [isLoading, user, router]);

  useEffect(() => {
    apiClient
      .getAuthConfig()
      .then((cfg) => setAllowRegistration(cfg.allow_employee_registration))
      .catch(() => setAllowRegistration(false));
  }, []);

  function validate(): boolean {
    const errors: Record<string, string> = {};
    if (mode === "register" && fullName.trim().length < 2) {
      errors.fullName = "Full name must be at least 2 characters.";
    }
    if (!email.trim() || !email.includes("@")) {
      errors.email = "Enter a valid work email address.";
    }
    if (mode === "register" && password.length < 8) {
      errors.password = "Password must be at least 8 characters.";
    } else if (mode === "login" && password.length === 0) {
      errors.password = "Password is required.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (!validate()) return;

    setSubmitting(true);
    try {
      const authenticatedUser =
        mode === "login"
          ? await login(email.trim(), password)
          : await register(fullName.trim(), email.trim(), password);

      notify(`Signed in as ${authenticatedUser.full_name}`, "success");
      router.replace(getHomeRouteForRole(authenticatedUser.role));
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.detail);
      } else {
        setFormError("Unable to connect to authentication service.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md bg-blue-600 text-white">
            <Shield className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">
              Enterprise IT Support Copilot
            </h1>
            <p className="text-xs text-slate-600">
              Sign in to get AI IT help, browse company guides, or manage tickets
            </p>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          {allowRegistration ? (
            <div
              role="tablist"
              aria-label="Authentication mode"
              className="mb-5 grid grid-cols-2 rounded-md bg-slate-100 p-1 text-sm"
            >
              <button
                type="button"
                role="tab"
                aria-selected={mode === "login"}
                onClick={() => {
                  setMode("login");
                  setFormError(null);
                  setFieldErrors({});
                }}
                className={`rounded py-1.5 font-medium transition ${
                  mode === "login"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "register"}
                onClick={() => {
                  setMode("register");
                  setFormError(null);
                  setFieldErrors({});
                }}
                className={`rounded py-1.5 font-medium transition ${
                  mode === "register"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Employee Sign up
              </button>
            </div>
          ) : (
            <h2 className="mb-5 text-base font-semibold text-slate-900">
              Sign in to your account
            </h2>
          )}

          {formError ? (
            <div
              role="alert"
              className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
            >
              {formError}
            </div>
          ) : null}

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            {mode === "register" ? (
              <FormField
                id="fullName"
                label="Full name"
                error={fieldErrors.fullName}
              >
                <input
                  id="fullName"
                  name="fullName"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
                />
              </FormField>
            ) : null}

            <FormField id="email" label="Work email" error={fieldErrors.email}>
              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
            </FormField>

            <FormField
              id="password"
              label="Password"
              error={fieldErrors.password}
              hint={
                mode === "register"
                  ? "Minimum 8 characters. Self-registration creates an Employee account."
                  : undefined
              }
            >
              <div className="relative">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 pr-10 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-400 hover:text-slate-600"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </FormField>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>
                    {mode === "login" ? "Signing in..." : "Creating account..."}
                  </span>
                </>
              ) : mode === "login" ? (
                "Sign in"
              ) : (
                "Create Employee Account"
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
