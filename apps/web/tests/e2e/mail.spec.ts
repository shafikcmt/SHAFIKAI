import { expect, test } from "@playwright/test";

test("mail page explains Gmail is not set up and shows an empty inbox", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Mail User");
  await page.getByLabel("Email").fill(`e2e-mail-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.getByRole("link", { name: "Mail" }).click();
  await expect(page.getByText("Mail is not set up on this server yet.")).toBeVisible();
  await expect(page.getByText("No mailbox connected yet.")).toBeVisible();
  await expect(page.getByText("No mail yet.")).toBeVisible();

  await page.goto("/app/mail?mail=denied");
  await expect(page.getByText("The mailbox was not connected because access was not allowed.")).toBeVisible();
});
