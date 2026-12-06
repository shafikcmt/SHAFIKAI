import { expect, test } from "@playwright/test";

test("chat streams a mock reply, persists it, and shows usage", async ({ page }) => {
  const email = `chat-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Cy");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill("Str0ng-e2e-passphrase-2");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  await page.getByRole("link", { name: "Chat" }).click();
  await page.getByLabel("Agent").uncheck(); // plain streaming chat
  await page.getByLabel("Message").fill("hello from the e2e test");
  await page.getByRole("button", { name: "Send" }).click();

  const messages = page.getByTestId("messages");
  await expect(messages).toContainText("hello from the e2e test");
  await expect(messages).toContainText("[mock:"); // deterministic mock provider reply
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByTestId("usage")).toContainText("free plan");
  await expect(page.getByTestId("usage")).toContainText("1 / 30 messages");
});
