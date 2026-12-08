import { expect, type Page } from "@playwright/test";

export const QA_PASS = "QaTestPass123!";
export const QA_EMPLOYEE = "employee.qa@acme-demo.com";
export const QA_SUPPORT = "support.qa@acme-demo.com";
export const QA_ADMIN = "admin.qa@acme-demo.com";

export interface RuntimeAudit {
  pageErrors: string[];
  consoleErrors: string[];
  server5xx: string[];
  requestFailures: string[];
}

export function attachAuditListeners(page: Page): RuntimeAudit {
  const audit: RuntimeAudit = {
    pageErrors: [],
    consoleErrors: [],
    server5xx: [],
    requestFailures: [],
  };

  page.on("pageerror", (err) => {
    audit.pageErrors.push(err.message);
  });

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      // Ignore expected browser network-error logs when intentionally testing invalid auth (401/403)
      if (!text.includes("status of 401") && !text.includes("status of 403") && !text.includes("status of 400")) {
        audit.consoleErrors.push(text);
      }
    }
  });

  page.on("response", (res) => {
    if (res.status() >= 500) {
      audit.server5xx.push(`${res.status()} ${res.url()}`);
    }
  });

  page.on("requestfailed", (req) => {
    const errText = req.failure()?.errorText ?? "unknown";
    if (!errText.includes("ERR_ABORTED")) {
      audit.requestFailures.push(`${req.method()} ${req.url()} (${errText})`);
    }
  });

  return audit;
}

export function assertCleanAudit(audit: RuntimeAudit): void {
  expect(audit.pageErrors, "Uncaught page errors").toEqual([]);
  expect(audit.consoleErrors, "Unexpected console errors").toEqual([]);
  expect(audit.server5xx, "Unexpected 5xx responses").toEqual([]);
  expect(audit.requestFailures, "Failed network requests").toEqual([]);
}

export async function loginAs(
  page: Page,
  email: string,
  password: string,
  expectedPathPrefix: string
): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(`**${expectedPathPrefix}**`);
}
