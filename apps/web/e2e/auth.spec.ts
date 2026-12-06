import { expect, test } from "@playwright/test";

test("signup, dashboard shell, settings, logout, login", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  const password = "Str0ng-e2e-passphrase-1";

  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login$/); // unauthenticated users are redirected

  await page.goto("/signup");
  await page.getByLabel("Name").fill("Eve");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Welcome, Eve" })).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByTestId("settings-email")).toHaveText(email);

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  // Next keeps previously visited routes mounted but hidden, so match visible inputs only.
  await page.locator("input[name=email]:visible").fill(email);
  await page.locator("input[name=password]:visible").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
});
