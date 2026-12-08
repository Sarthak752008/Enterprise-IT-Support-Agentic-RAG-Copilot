import { expect, test } from "@playwright/test";
import {
  QA_EMPLOYEE,
  QA_PASS,
  QA_SUPPORT,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("End-to-End Ticket Lifecycle & Cross-User Isolation", () => {
  test("draft reject, draft confirm, support claim/comment/resolve, employee public-only view & reopen", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");

    await page.getByRole("link", { name: "AI Support" }).first().click();
    await page.waitForURL("**/employee/support");
    await page.getByRole("button", { name: "New Chat" }).first().click();

    // 1. Trigger a ticket draft and REJECT it
    const composer = page.getByLabel("Describe your IT issue");
    await composer.fill("How do I configure our internal SAP GUI SSO plugin on Ubuntu 24.04?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByRole("button", { name: "Reject Draft" }).last()).toBeVisible({
      timeout: 35_000,
    });
    await page.getByRole("button", { name: "Reject Draft" }).last().click();
    await expect(page.getByText(/Ticket draft rejected/i).last()).toBeVisible();

    // 2. Trigger a ticket draft and CONFIRM it
    const uniqueIssue = `Corporate desk phone VoIP extension has no dial tone ${Date.now()}`;
    await composer.fill(uniqueIssue);
    await page.getByRole("button", { name: "Send" }).click();
    await expect(
      page.getByRole("button", { name: "Confirm & Create Ticket" }).last()
    ).toBeVisible({ timeout: 35_000 });
    await page.getByRole("button", { name: "Confirm & Create Ticket" }).last().click();

    const createdBanner = page.getByText(/Ticket Created: IT-\d+/).last();
    await expect(createdBanner).toBeVisible();
    const bannerText = await createdBanner.textContent();
    const ticketMatch = bannerText?.match(/IT-\d+/);
    expect(ticketMatch).not.toBeNull();
    const ticketNumber = ticketMatch![0];

    // Sign out employee
    await page.getByRole("button", { name: /QA Employee/i }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/login");

    // 3. Support Agent claims, posts internal + public comments, and resolves
    await loginAs(page, QA_SUPPORT, QA_PASS, "/support");
    await page.getByRole("button", { name: ticketNumber }).click();

    await expect(page.getByRole("button", { name: "Claim Ticket" })).toBeVisible();
    await page.getByRole("button", { name: "Claim Ticket" }).click();
    await expect(page.getByText("Ticket claimed.")).toBeVisible();

    // Internal note
    await page.getByLabel("Internal Note").check();
    await page.getByPlaceholder("Write a reply...").fill("INTERNAL_SECRET_DIAGNOSIS_NOTE");
    await page.getByRole("button", { name: "Post Comment" }).click();
    await expect(page.getByText("INTERNAL_SECRET_DIAGNOSIS_NOTE")).toBeVisible();

    // Public reply
    await page.getByLabel("Public Reply").check();
    await page.getByPlaceholder("Write a reply...").fill("PUBLIC_TROUBLESHOOTING_UPDATE");
    await page.getByRole("button", { name: "Post Comment" }).click();
    await expect(page.getByText("PUBLIC_TROUBLESHOOTING_UPDATE")).toBeVisible();

    // Resolve ticket
    await page
      .getByPlaceholder("Document root cause and verified fix...")
      .fill("Reset SSO token and verified VPN connection.");
    await page.getByRole("button", { name: "Mark Resolved" }).click();
    await expect(page.getByText(/Ticket resolved/i)).toBeVisible();
    await page.getByRole("button", { name: "Close ticket drawer" }).click();

    // Sign out support agent
    await page.getByRole("button", { name: /QA Support Agent/i }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/login");

    // 4. Employee views ticket: sees public reply, NEVER internal note, and can reopen
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");
    await page.getByRole("link", { name: "My Tickets" }).first().click();
    await page.waitForURL("**/employee/tickets");
    await page.getByRole("button", { name: ticketNumber }).click();

    await expect(page.getByText("PUBLIC_TROUBLESHOOTING_UPDATE")).toBeVisible();
    await expect(page.getByText("INTERNAL_SECRET_DIAGNOSIS_NOTE")).toHaveCount(0);

    await page.getByRole("button", { name: "Reopen Ticket" }).click();
    await expect(page.getByText("Ticket reopened.")).toBeVisible();

    assertCleanAudit(audit);
  });
});
