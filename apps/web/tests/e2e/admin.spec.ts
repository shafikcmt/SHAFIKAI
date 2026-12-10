import { expect, test } from "@playwright/test";

test("the admin area is hidden from customers", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Customer");
  await page.getByLabel("Email").fill(`e2e-cust-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await expect(page.getByRole("link", { name: "Admin" })).toHaveCount(0);
  const res = await page.goto("/app/admin");
  expect(res?.status()).toBe(404);
});
