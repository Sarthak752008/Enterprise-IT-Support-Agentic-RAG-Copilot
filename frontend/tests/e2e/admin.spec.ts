import { expect, test } from "@playwright/test";
import {
  QA_ADMIN,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("Admin Portal Full QA", () => {
  test("overview, user management, KB upload/dedup/reprocess/archive, analytics, audit logs, and SLA settings", async ({
    page,
  }) => {
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_ADMIN, QA_PASS, "/admin");

    // 1. Overview
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
    await expect(page.getByText("System Operational Summary")).toBeVisible();
    await expect(page.getByText(/MongoDB:/)).toBeVisible();
    await expect(page.getByText("Active Users")).toBeVisible();
    await expect(page.getByText("Indexed Documents")).toBeVisible();

    // 2. Users & Roles
    await page.getByRole("link", { name: "Users & Roles" }).first().click();
    await page.waitForURL("**/admin/users");
    await expect(page.getByText(QA_ADMIN)).toBeVisible();

    // 3. Knowledge Base Upload, Dedup, Detail Drawer, Reprocess & Archive
    await page.getByRole("link", { name: "Knowledge Base" }).first().click();
    await page.waitForURL("**/admin/knowledge");

    const uniqueTag = `M9_QA_DOC_${Date.now()}`;
    const txtBuffer = Buffer.from(
      `# ${uniqueTag}\nTroubleshooting guide for ${uniqueTag} error ERR_M9_999.`,
      "utf-8"
    );

    // Open Upload modal and test invalid extension
    await page.getByRole("button", { name: "Upload Document" }).click();
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: "malware.exe",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("MZ"),
    });
    await expect(page.getByText(/Unsupported file type/i)).toBeVisible();

    // Upload valid .txt document
    await fileInput.setInputFiles({
      name: `${uniqueTag}.txt`,
      mimeType: "text/plain",
      buffer: txtBuffer,
    });
    await page.getByLabel("Document Title").fill(uniqueTag);
    await page.getByRole("button", { name: "Upload & Ingest" }).click();
    await expect(page.getByRole("button", { name: new RegExp(uniqueTag) }).first()).toBeVisible({
      timeout: 45_000,
    });

    // Open detail drawer
    await page.getByRole("button", { name: new RegExp(uniqueTag) }).first().click();
    await expect(page.getByText("SHA-256 Checksum")).toBeVisible();
    await page.getByRole("button", { name: "Close document details" }).click();

    // Duplicate upload shows deduplicated notice
    await page.getByRole("button", { name: "Upload Document" }).click();
    await page.locator('input[type="file"]').setInputFiles({
      name: `${uniqueTag}.txt`,
      mimeType: "text/plain",
      buffer: txtBuffer,
    });
    await page.getByLabel("Document Title").fill(`${uniqueTag} Dup`);
    await page.getByRole("button", { name: "Upload & Ingest" }).click();
    await expect(page.getByText(/deduplicated/i)).toBeVisible();

    // Archive uploaded test doc
    const row = page.locator("tr", { hasText: uniqueTag }).first();
    await row.getByRole("button", { name: "Archive" }).click();
    await page.getByRole("button", { name: "Confirm" }).click();
    await expect(page.getByText(`Archived "${uniqueTag}"`)).toBeVisible();

    // Docs Editor: create a new Markdown guide, then edit it to v2 and archive
    const editorTitle = `M10_EDITOR_${Date.now()}`;
    await page.getByRole("button", { name: "New Doc (Editor)" }).click();
    await page.getByLabel("Document Title").fill(editorTitle);
    await page
      .getByLabel("Markdown document content")
      .fill(`# ${editorTitle}\nInitial guide from Docs Editor.`);
    await page.getByRole("button", { name: "Create & Index Doc" }).click();
    await expect(page.getByRole("button", { name: new RegExp(editorTitle) }).first()).toBeVisible({
      timeout: 35_000,
    });

    const editorRow = page.locator("tr", { hasText: editorTitle }).first();
    await editorRow.getByRole("button", { name: "Edit in Docs" }).click();
    await page
      .getByLabel("Markdown document content")
      .fill(`# ${editorTitle}\nUpdated v2 guide from Docs Editor.`);
    await page.getByRole("button", { name: "Save New Version & Index" }).click();
    await expect(page.getByText(/v2,/)).toBeVisible({ timeout: 35_000 });
    await editorRow.getByRole("button", { name: "Archive" }).click();
    await page.getByRole("button", { name: "Confirm" }).click();

    // 4. Analytics, Proactive Insights & RAG Benchmark
    await page.getByRole("link", { name: "Analytics" }).first().click();
    await page.waitForURL("**/admin/analytics");
    await expect(page.getByText("AI Responses")).toBeVisible();
    await expect(page.getByText("Source Route Distribution")).toBeVisible();
    await expect(
      page.getByText("Proactive Issue Detection & Knowledge Freshness")
    ).toBeVisible();
    await page.getByRole("button", { name: "Run RAG Benchmark" }).click();
    await expect(page.getByText(/Recall@5:/)).toBeVisible({ timeout: 25_000 });

    // 5. Audit Logs
    await page.getByRole("link", { name: "Audit Logs" }).first().click();
    await page.waitForURL("**/admin/audit");
    await expect(
      page.locator("table").getByText("document.uploaded").first()
    ).toBeVisible();
    await page.getByLabel("Filter by audit action").selectOption("document.archived");
    await expect(
      page.locator("table").getByText("document.archived").first()
    ).toBeVisible();

    // 6. Settings (SLA Policy Editor & Enterprise ITSM / M365 Connectors)
    await page.getByRole("link", { name: "Settings" }).first().click();
    await page.waitForURL("**/admin/settings");
    await expect(page.getByText("P1", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Save" }).first().click();
    await expect(page.getByText(/Saved P1 SLA policy/i)).toBeVisible();
    await expect(page.getByText("ServiceNow ITSM")).toBeVisible();
    await page.getByRole("button", { name: "Test Sync" }).first().click();
    await expect(page.getByText(/simulated_ok/i).first()).toBeVisible();

    assertCleanAudit(audit);
  });
});
