import { expect, test } from "@playwright/test";
import {
  QA_EMPLOYEE,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("Employee Portal Navigation & Pages", () => {
  test("all sidebar links, overview cards, profile, and refresh persistence", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");

    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
    await expect(page.getByText("My Active Tickets")).toBeVisible();
    await expect(page.getByText("Saved Conversations")).toBeVisible();

    const routes: Array<{ link: string; url: string; heading: string }> = [
      { link: "AI Support", url: "/employee/support", heading: "AI Support" },
      { link: "My Tickets", url: "/employee/tickets", heading: "My Tickets" },
      { link: "Knowledge Base", url: "/employee/knowledge", heading: "Knowledge Base" },
      { link: "My Conversations", url: "/employee/conversations", heading: "My Conversations" },
      { link: "Profile", url: "/employee/profile", heading: "Profile" },
      { link: "Overview", url: "/employee", heading: "Overview" },
    ];

    for (const r of routes) {
      await page.getByRole("link", { name: r.link }).first().click();
      await page.waitForURL(`**${r.url}`);
      await expect(page.getByRole("heading", { name: r.heading })).toBeVisible();
    }

    // Profile displays authenticated user details after reload
    await page.getByRole("link", { name: "Profile" }).first().click();
    await page.waitForURL("**/employee/profile");
    await page.reload();
    await expect(page.getByText(QA_EMPLOYEE)).toBeVisible();
    await expect(page.getByText("employee", { exact: true }).first()).toBeVisible();

    assertCleanAudit(audit);
  });
});
