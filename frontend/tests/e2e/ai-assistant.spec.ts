import { expect, test } from "@playwright/test";
import {
  QA_EMPLOYEE,
  QA_PASS,
  assertCleanAudit,
  attachAuditListeners,
  loginAs,
} from "./helpers";

test.describe("AI Support Assistant & Conversations", () => {
  test("greeting, IT query, streaming, feedback, conversation history & refresh persistence", async ({
    page,
  }) => {
    test.setTimeout(120_000);
    const audit = attachAuditListeners(page);
    await loginAs(page, QA_EMPLOYEE, QA_PASS, "/employee");

    await page.getByRole("link", { name: "AI Support" }).first().click();
    await page.waitForURL("**/employee/support");
    await expect(page.getByText("Chat History")).toBeVisible({ timeout: 15_000 });

    // Start a fresh conversation and verify empty state
    await page.getByRole("button", { name: "New Chat" }).first().click();
    await expect(page.getByText("How can IT Support help you today?")).toBeVisible();

    // Open & close Ingest Company Document modal
    await page.getByRole("button", { name: "Ingest Company Document" }).first().click();
    await expect(
      page.getByRole("heading", { name: "Ingest Company Document" })
    ).toBeVisible();
    await expect(
      page.getByText(
        "Upload PDF, TXT, Markdown, or DOCX. The document is chunked, embedded, and indexed into Pinecone."
      )
    ).toBeVisible();
    await expect(page.getByLabel("Admin API Key")).toBeVisible();
    await expect(page.getByRole("button", { name: "Index Document" })).toBeVisible();
    await page.getByRole("button", { name: "Close modal" }).click();

    // 1. Greeting route
    const composer = page.getByLabel("Describe your IT issue");
    await composer.fill("Hello");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText("Direct Response").first()).toBeVisible({
      timeout: 35_000,
    });

    // 2. IT question (live Groq Private KB or honest degraded mode)
    await composer.fill("How do I fix AcmeVPN error ERR_VPN_401?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(composer).toBeEnabled({
      timeout: 60_000,
    });
    await expect(
      page.getByRole("button", { name: "Helpful", exact: true }).nth(1)
    ).toBeVisible();

    // 3. Feedback thumbs up on the second assistant response
    await page.getByRole("button", { name: "Helpful", exact: true }).nth(1).click();
    await expect(page.getByText("Feedback recorded.")).toBeVisible();

    // 4. Open collapsible Agent Trace panel and verify real LangGraph nodes
    await page.getByRole("button", { name: "Agent Trace" }).click();
    await expect(page.getByRole("heading", { name: "Agent Trace" })).toBeVisible();
    await expect(page.getByText("KB Retrieval")).toBeVisible();
    await expect(page.getByText("Evidence Grading")).toBeVisible();
    await page.getByRole("button", { name: "Close Agent Trace" }).click();

    // 5. Secret redaction guard prevents leaking passwords in chat
    await composer.fill("my password is 1234");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText("my password is [REDACTED]").first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText(/Please never share credentials/i).first()).toBeVisible();

    // 5.5 Diagnostic tool + Approval Gate + Post-action verification
    await composer.fill(
      "My VPN remains stuck on Connecting for vpn.northstar.example on laptop-042."
    );
    await page.getByRole("button", { name: "Send" }).click();
    const approvalCard = page.getByTestId("approval-gate-card").first();
    await expect(approvalCard).toBeVisible({ timeout: 60_000 });
    await expect(approvalCard).toContainText("reset vpn client profile");
    await approvalCard
      .getByRole("button", { name: "Approve simulated action" })
      .click();
    await expect(approvalCard).toContainText("executed", { timeout: 15_000 });
    await expect(approvalCard).toContainText("Post-action verification: passed");

    // 6. Attach a private file to the conversation, filter chat history, and verify Export (.md)
    await page.getByLabel("Attach private file to chat").setInputFiles({
      name: "local-diag.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Diagnostic adapter log ERR_LOCAL_777"),
    });
    await expect(page.getByText("Private chat files:")).toBeVisible({ timeout: 25_000 });
    await expect(page.getByText("local-diag.txt", { exact: true })).toBeVisible();
    await expect(page.getByLabel("Filter chat history")).toBeVisible();
    await expect(page.getByRole("button", { name: "Export (.md)" })).toBeVisible();

    // 6. Reload persists conversation & messages (no Refresh button)
    await expect(page.getByRole("button", { name: "Refresh" })).toHaveCount(0);
    await page.reload();
    await expect(
      page.getByText("How do I fix AcmeVPN error ERR_VPN_401?").first()
    ).toBeVisible({ timeout: 15_000 });

    // 7. My Conversations lists the thread, supports search/export, and opens it with ?conv=
    await page.getByRole("link", { name: "My Conversations" }).first().click();
    await page.waitForURL("**/employee/conversations");
    await expect(page.getByLabel("Search conversations")).toBeVisible();
    await expect(page.getByRole("link", { name: "Open Chat" }).first()).toBeVisible();
    await page.getByRole("link", { name: "Open Chat" }).first().click();
    await page.waitForURL("**/employee/support?conv=*");

    // 8. Delete All Chats from AI Support with confirmation dialog
    await page.getByRole("button", { name: "Delete All Chats" }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("dialog").getByRole("button", { name: "Delete All Chats" }).click();
    await expect(page.getByText("All chats deleted.")).toBeVisible();

    assertCleanAudit(audit);
  });
});
