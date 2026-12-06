import { expect, test } from "@playwright/test";

test("sandbox subscribe upgrades the plan, grants credits, and cancel keeps access to period end", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Fay");
  await page.getByLabel("Email").fill(`bill-${Date.now()}@example.com`);
  await page.getByLabel(/^Password/).fill("Str0ng-e2e-passphrase-4");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page.getByTestId("current-plan")).toContainText("free");
  await expect(page.getByRole("article", { name: "Pro plan" })).toContainText("৳1499.00");
  await page.getByRole("button", { name: "USD" }).click();
  await expect(page.getByRole("article", { name: "Pro plan" })).toContainText("$14.99");

  await page.getByRole("button", { name: "Choose Pro" }).click();
  await expect(page.getByRole("heading", { name: "Sandbox checkout" })).toBeVisible();
  await page.getByRole("button", { name: "Simulate successful payment" }).click();

  await expect(page).toHaveURL(/\/dashboard\/billing$/);
  await expect(page.getByTestId("current-plan")).toContainText("pro");
  await expect(page.getByTestId("current-plan")).toContainText("active");
  await expect(page.getByTestId("credits")).toHaveText("Credits: 2000");
  await expect(page.getByTestId("payments")).toContainText("succeeded");

  await page.getByRole("button", { name: "Cancel subscription" }).click();
  await expect(page.getByTestId("current-plan")).toContainText("ends at period end");
});
