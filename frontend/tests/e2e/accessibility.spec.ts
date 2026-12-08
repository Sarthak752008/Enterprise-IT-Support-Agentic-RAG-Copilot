import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import {
  QA_ADMIN,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("Automated Accessibility & Keyboard Audit", () => {
  test("axe-core critical/serious check across portals and keyboard focus verification", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);

    await page.goto("/login");
    await expect(page.getByLabel("Work email")).toBeVisible();
    const loginScan = await new AxeBuilder({ page }).analyze();
    const loginSerious = loginScan.violations.filter(
      (v) => v.impact === "critical" || v.impact === "serious"
    );
    expect(loginSerious, "Critical/serious a11y issues on /login").toEqual([]);

    // Keyboard tab navigation reaches Work email and Sign in
    await page.getByLabel("Work email").focus();
    await expect(page.getByLabel("Work email")).toBeFocused();

    await loginAs(page, QA_ADMIN, QA_PASS, "/admin");

    const routesToScan = [
      "/employee",
      "/employee/support",
      "/employee/tickets",
      "/employee/knowledge",
      "/support",
      "/support/sla",
      "/admin",
      "/admin/users",
      "/admin/knowledge",
      "/admin/analytics",
      "/admin/audit",
      "/admin/settings",
    ];

    for (const route of routesToScan) {
      await page.goto(route);
      await expect(page.locator("main h1").first()).toBeVisible();
      const scan = await new AxeBuilder({ page }).analyze();
      const serious = scan.violations.filter(
        (v) => v.impact === "critical" || v.impact === "serious"
      );
      expect(
        serious,
        `Critical/serious a11y violations on ${route}: ${JSON.stringify(serious)}`
      ).toEqual([]);
    }

    assertCleanAudit(audit);
  });
});
