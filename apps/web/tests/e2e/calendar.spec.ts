import { expect, test } from "@playwright/test";

test("calendar page explains Google Calendar is not set up", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Calendar User");
  await page.getByLabel("Email").fill(`e2e-cal-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.getByRole("link", { name: "Calendar" }).click();
  await expect(page.getByText("Google Calendar is not set up on this server yet.")).toBeVisible();
  await expect(page.getByText("Connect a calendar to see your events.")).toBeVisible();

  await page.goto("/app/calendar?calendar=denied");
  await expect(page.getByText("Google Calendar was not connected because access was not allowed.")).toBeVisible();
});
