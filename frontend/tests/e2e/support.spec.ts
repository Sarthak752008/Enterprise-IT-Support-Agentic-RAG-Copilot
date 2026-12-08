import { expect, test } from "@playwright/test";
import {
  QA_PASS,
  QA_SUPPORT,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("IT Support Portal", () => {
  test("work queue filters, assigned tickets, SLA overview, and RBAC restriction", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_SUPPORT, QA_PASS, "/support");

    await expect(page.getByRole("heading", { name: "Work Queue" })).toBeVisible();
    await page.getByLabel("Filter by priority").selectOption("P3");
    await page.getByLabel("Filter by priority").selectOption("");

    await page.getByRole("link", { name: "My Assigned Tickets" }).first().click();
    await page.waitForURL("**/support/assigned");
    await expect(page.getByRole("heading", { name: "My Assigned Tickets" })).toBeVisible();

    await page.getByRole("link", { name: "SLA Overview" }).first().click();
    await page.waitForURL("**/support/sla");
    await expect(page.getByRole("heading", { name: "SLA Overview" })).toBeVisible();
    await expect(page.getByText("First Response Target")).toBeVisible();
    await expect(page.getByText("P1", { exact: true })).toBeVisible();

    // Support agent cannot access Admin portal
    await page.goto("/admin");
    await expect(page.getByText("Access Restricted")).toBeVisible();

    assertCleanAudit(audit);
  });
});
