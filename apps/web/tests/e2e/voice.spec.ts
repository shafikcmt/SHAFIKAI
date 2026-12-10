import { expect, test } from "@playwright/test";

test("push-to-talk puts the transcript in the message box", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Voice User");
  await page.getByLabel("Email").fill(`e2e-voice-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);

  await page.goto("/app/chat");
  await page.getByRole("button", { name: "Speak" }).click();
  // The mic indicator is visible only while recording.
  const stop = page.getByRole("button", { name: "Stop listening" });
  await expect(stop).toBeVisible();
  await page.waitForTimeout(1200);
  await stop.click();
  await expect(stop).toHaveCount(0);
  // The offline mock backend returns a fixed transcript; it is not sent until the user does.
  await expect(page.getByLabel("Ask your assistant anything…")).toHaveValue(/\[mock transcript auto/);
  await expect(page.locator('[data-role="user"]')).toHaveCount(0);

  await page.getByLabel("Read replies aloud").check();
  await page.reload();
  await expect(page.getByLabel("Read replies aloud")).toBeChecked();
});
