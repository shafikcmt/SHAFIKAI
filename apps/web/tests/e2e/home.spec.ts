import { expect, test } from "@playwright/test";

test("home page shows API health", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("api-status")).toContainText("API: ok");
});
