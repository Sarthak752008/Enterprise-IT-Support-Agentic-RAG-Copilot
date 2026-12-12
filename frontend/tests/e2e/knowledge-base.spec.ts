import { expect, test } from "@playwright/test";
import {
  QA_EMPLOYEE,
  QA_PASS,
  QA_SUPPORT,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("Knowledge Base Search & Support Diagnostics", () => {
  test("employee searches KB with valid, empty, and no-result queries", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");

    await page.getByRole("link", { name: "Knowledge Base" }).first().click();
    await page.waitForURL("**/employee/knowledge");

    // Initial authorized list loads
    await expect(page.getByText(/Authorized Guides/i)).toBeVisible();

    // Search for VPN error code
    const searchInput = page.getByLabel("Search knowledge base");
    await searchInput.fill("ERR_VPN_401");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(
      page.getByText("Corporate VPN Troubleshooting Guide").first()
    ).toBeVisible({ timeout: 20_000 });

    // Search for MFA policy
    await searchInput.fill("MFA one-time code");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(
      page.getByText("Password & MFA Security Policy").first()
    ).toBeVisible({ timeout: 20_000 });

    // Empty search returns to authorized guides list & View opens Document Reader
    await searchInput.fill("");
    await expect(page.getByText(/Authorized Guides/i)).toBeVisible();
    await page.getByRole("button", { name: "View" }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByRole("dialog").getByRole("button", { name: "Download" })).toBeVisible();
    await page.getByRole("button", { name: "Close document viewer" }).click();

    // No-result / out-of-distribution gibberish search completes cleanly without errors
    await searchInput.fill("zzzxxyy_nonexistent_9999");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByText(/Retrieved \d+ source/i)).toBeVisible({
      timeout: 20_000,
    });

    assertCleanAudit(audit);
  });

  test("support agent sees Retrieval Diagnostics panel", async ({ page }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_SUPPORT, QA_PASS, "/support");

    await page.getByRole("link", { name: "Knowledge Base" }).first().click();
    await page.waitForURL("**/support/knowledge");

    await page.getByLabel("Retrieval Diagnostics").check();
    await page.getByLabel("Search knowledge base").fill("ERR_VPN_401");
    await page.getByRole("button", { name: "Search" }).click();

    await expect(
      page.getByText("Retrieval Diagnostics (Support / Admin)")
    ).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText(/BM25 Candidates/i)).toBeVisible();
    await expect(page.getByText(/Dense Candidates/i)).toBeVisible();

    assertCleanAudit(audit);
  });
});
