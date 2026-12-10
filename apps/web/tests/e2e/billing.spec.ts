import { expect, test } from "@playwright/test";

test("billing page shows the Free plan and that payments are off", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Billing User");
  await page.getByLabel("Email").fill(`e2e-bill-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.getByRole("link", { name: "Plan & billing" }).click();
  await expect(page.getByTestId("current-plan")).toHaveText("Free");
  await expect(page.getByText("You are on the Free plan.")).toBeVisible();
  await expect(page.getByText("No payments yet.")).toBeVisible();

  await page.goto("/app/billing?payment=canceled");
  await expect(page.getByText("Payment canceled.")).toBeVisible();
});
