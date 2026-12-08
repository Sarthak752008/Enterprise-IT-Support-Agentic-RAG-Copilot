import { expect, test } from "@playwright/test";
import {
  QA_EMPLOYEE,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("Authentication & Session Flows", () => {
  test("empty validation, password toggle, invalid login, register, refresh persistence, and logout", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);

    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Enterprise IT Support Copilot" })).toBeVisible();

    // Empty form submission triggers client validation
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Enter a valid work email address.")).toBeVisible();
    await expect(page.getByText("Password is required.")).toBeVisible();

    // Password show/hide toggle
    const pwdInput = page.getByLabel("Password", { exact: true });
    await pwdInput.fill("TestSecret123!");
    await expect(pwdInput).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(pwdInput).toHaveAttribute("type", "text");
    await page.getByRole("button", { name: "Hide password" }).click();
    await expect(pwdInput).toHaveAttribute("type", "password");

    // Invalid login shows generic error without leaking email existence
    await page.getByLabel("Work email").fill(QA_EMPLOYEE);
    await pwdInput.fill("WrongPassword!");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Invalid email or password")).toBeVisible();

    // Register a fresh employee account
    const uniqueEmail = `auth.m9.${Date.now()}@acme-demo.com`;
    await page.getByRole("tab", { name: "Employee Sign up" }).click();
    await page.getByLabel("Full name").fill("M9 Auth Tester");
    await page.getByLabel("Work email").fill(uniqueEmail);
    await page.getByLabel("Password", { exact: true }).fill(QA_PASS);
    await page.getByRole("button", { name: "Create Employee Account" }).click();
    await page.waitForURL("**/employee");

    // Refresh preserves session via HttpOnly refresh cookie + CSRF
    await page.reload();
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

    // Logout clears session and blocks protected route
    await page.getByRole("button", { name: /M9 Auth Tester/i }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/login");

    await page.goto("/employee");
    await page.waitForURL("**/login");

    // Valid sign in with seeded QA Employee
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

    assertCleanAudit(audit);
  });
});
