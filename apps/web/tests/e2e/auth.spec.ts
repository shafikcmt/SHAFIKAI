import { expect, test } from "@playwright/test";

test("sign up, see dashboard, log out, log in again", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  const password = "E2e-Strong-Pass-2026!";

  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Test User");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByTestId("greeting")).toContainText("Hello, Test User");
  await expect(page.getByTestId("workspace-name")).toContainText("Test User's workspace");

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/app");
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Email or password is incorrect.")).toBeVisible();

  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/app$/);
});

test("settings switch the interface to Bangla", async ({ page }) => {
  const email = `e2e-bn-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Karim");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("combobox", { name: "Language" }).selectOption("bn");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("heading", { name: "সেটিংস" })).toBeVisible();
});
