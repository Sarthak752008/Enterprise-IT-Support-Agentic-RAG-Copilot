"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, KeyRound, Loader2, Shield } from "lucide-react";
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

  const [devAccounts, setDevAccounts] = useState<
    Array<{ email: string; full_name: string; role: string }>
  >([]);
  const [pinTargetEmail, setPinTargetEmail] = useState<string | null>(null);
  const [pinValue, setPinValue] = useState("");
  const [pinError, setPinError] = useState<string | null>(null);
  const [revealedPasswords, setRevealedPasswords] = useState<
    Record<string, string>
  >({});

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
    apiClient
      .listDevAccounts()
      .then(setDevAccounts)
      .catch(() => setDevAccounts([]));
  }, []);

  async function handlePinReveal(targetEmail: string) {
    setPinError(null);
    if (!pinValue.trim()) {
      setPinError("Enter Dev PIN to reveal password.");
      return;
    }
    try {
      const res = await apiClient.revealDevPassword(targetEmail, pinValue.trim());
      setRevealedPasswords((prev) => ({ ...prev, [targetEmail]: res.password }));
      setEmail(res.email);
      setPassword(res.password);
      setMode("login");
      setPinTargetEmail(null);
      setPinValue("");
      notify(`Filled credentials for ${res.email}`, "info");
    } catch (err) {
      setPinError(err instanceof ApiError ? err.detail : "Incorrect PIN.");
    }
  }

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

          {devAccounts.length > 0 && mode === "login" ? (
            <div className="border-t border-slate-200 pt-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold text-slate-700">
                  Quick Workspace Accounts
                </p>
                <span className="text-[11px] text-slate-600">PIN-gated</span>
              </div>
              <div className="space-y-1.5">
                {devAccounts.map((acc) => {
                  const revealed = revealedPasswords[acc.email];
                  const isPrompting = pinTargetEmail === acc.email;
                  return (
                    <div
                      key={acc.email}
                      className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="font-medium text-slate-900 truncate">
                            {acc.full_name}{" "}
                            <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-700 border border-slate-200">
                              {acc.role === "admin"
                                ? "Admin"
                                : acc.role === "support_agent"
                                ? "Support"
                                : "Employee"}
                            </span>
                          </p>
                          <p className="text-[11px] text-slate-600 truncate">
                            {acc.email}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => {
                              setEmail(acc.email);
                              if (revealed) setPassword(revealed);
                            }}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                          >
                            Use
                          </button>
                          <button
                            type="button"
                            aria-label={`Reveal password for ${acc.email}`}
                            onClick={() => {
                              setPinError(null);
                              if (revealed) {
                                setEmail(acc.email);
                                setPassword(revealed);
                                return;
                              }
                              setPinTargetEmail(isPrompting ? null : acc.email);
                              setPinValue("");
                            }}
                            className="rounded border border-slate-300 bg-white p-1 text-slate-700 hover:bg-slate-100"
                            title="Unlock password with Dev PIN"
                          >
                            <KeyRound className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                      {revealed ? (
                        <p className="font-mono text-[11px] text-emerald-700">
                          Password: {revealed}
                        </p>
                      ) : null}
                      {isPrompting ? (
                        <div className="flex items-center gap-1.5 pt-1">
                          <input
                            type="password"
                            aria-label="Developer PIN"
                            value={pinValue}
                            onChange={(e) => setPinValue(e.target.value)}
                            placeholder="Enter PIN (2026)"
                            className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                          />
                          <button
                            type="button"
                            onClick={() => handlePinReveal(acc.email)}
                            className="rounded bg-blue-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-700"
                          >
                            Unlock
                          </button>
                        </div>
                      ) : null}
                      {isPrompting && pinError ? (
                        <p className="text-[11px] text-rose-700">{pinError}</p>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
