import { expect, test } from "@playwright/test";

test("home page shows API: ok", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("api-health")).toHaveText("API: ok");
});
