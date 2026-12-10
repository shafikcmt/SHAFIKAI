import { expect, test } from "@playwright/test";

test("mail page offers other mail when Gmail and Outlook are not set up", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Mail User");
  await page.getByLabel("Email").fill(`e2e-mail-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.getByRole("link", { name: "Mail" }).click();
  // No Google or Microsoft app on the test server: only the IMAP option is offered.
  await expect(page.getByRole("button", { name: "Connect Gmail" })).toHaveCount(0);
  await page.getByRole("button", { name: "Other mail (IMAP)" }).click();
  await expect(page.getByLabel("App password")).toBeVisible();
  await page.getByLabel("Email", { exact: true }).fill("someone@yahoo.com");
  await page.getByLabel("App password").click();
  await expect(page.getByText("Server settings found for this provider.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByLabel("App password")).toHaveCount(0);
  await expect(page.getByText("No mailbox connected yet.")).toBeVisible();
  await expect(page.getByText("No mail yet.")).toBeVisible();

  await page.goto("/app/mail?mail=denied");
  await expect(page.getByText("The mailbox was not connected because access was not allowed.")).toBeVisible();
});
