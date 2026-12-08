import { expect, test } from "@playwright/test";
import path from "node:path";
import {
  QA_ADMIN,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../../artifacts/m9/screenshots");

const VIEWPORTS = [
  { name: "desktop-1920", width: 1920, height: 1080 },
  { name: "desktop-1440", width: 1440, height: 900 },
  { name: "desktop-1366", width: 1366, height: 768 },
  { name: "tablet-768", width: 768, height: 1024 },
  { name: "mobile-390", width: 390, height: 844 },
  { name: "mobile-360", width: 360, height: 800 },
];

test.describe("Responsive Layout & Screenshot Audit", () => {
  test("check overflow, mobile drawer, and capture screenshots across 6 viewports", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);

    // Capture login page on desktop & mobile
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/login");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "login-1440.png"), fullPage: true });

    await loginAs(page, QA_ADMIN, QA_PASS, "/admin");

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/admin/users");
      await expect(page.getByRole("heading", { name: "Users & Roles" })).toBeVisible();

      const hasHorizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1
      );
      expect(
        hasHorizontalOverflow,
        `Unexpected horizontal overflow at ${vp.name} (${vp.width}x${vp.height})`
      ).toBe(false);

      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `admin-users-${vp.name}.png`),
        fullPage: true,
      });
    }

    // Verify mobile drawer opens & closes on 390px
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/admin");
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    await expect(page.getByRole("button", { name: "Close navigation" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "admin-mobile-drawer-390.png"),
      fullPage: true,
    });
    await page.getByRole("button", { name: "Close navigation" }).click();

    // Capture Employee AI Support & Support Work Queue at 1440x900
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/employee/support");
    await expect(page.getByRole("heading", { name: "AI Support" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "employee-support-1440.png"),
      fullPage: true,
    });

    await page.goto("/support");
    await expect(page.getByRole("heading", { name: "Work Queue" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "support-queue-1440.png"),
      fullPage: true,
    });

    assertCleanAudit(audit);
  });
});
