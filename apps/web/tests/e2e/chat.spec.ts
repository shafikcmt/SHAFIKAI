import { expect, test, type Page } from "@playwright/test";

async function signUp(page: Page, name: string) {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(`e2e-chat-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
}

test("chat streams a reply from the mock model and shows usage", async ({ page }) => {
  await signUp(page, "Chat User");
  await expect(page.getByText("AI usage")).toBeVisible();

  await page.getByRole("link", { name: "Chat", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/chat$/);
  await page.getByLabel("Ask your assistant anything…").fill("hello **world**");
  await page.getByRole("button", { name: "Send" }).click();

  const reply = page.locator('[data-role="assistant"][data-status="complete"]');
  await expect(reply).toBeVisible();
  await expect(reply).toContainText("hello world");
  await expect(reply.locator("strong")).toHaveText("world");
  await expect(page.getByRole("button", { name: "hello **world**", exact: true })).toBeVisible();

  // The chat and its messages survive a reload.
  await page.reload();
  await page.getByRole("button", { name: "hello **world**", exact: true }).click();
  await expect(page.locator('[data-role="assistant"]')).toContainText("hello world");

  await page.goto("/app");
  // Today's meter now shows tokens used by that reply (more than zero).
  await expect(page.getByText(/^[1-9][\d,]* \/ 20,000 tokens$/).first()).toBeVisible();
});

test("an API key is saved, shown only by its last 4 characters, and deleted", async ({ page }) => {
  await signUp(page, "Key User");
  await page.getByRole("link", { name: "Settings" }).click();
  const secret = "sk-e2e-not-a-real-key-7Q9z";
  await page.getByLabel("Provider").selectOption("openai");
  await page.getByLabel("API key").fill(secret);
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.getByText("ends with …7Q9z")).toBeVisible();
  await expect(page.getByLabel("API key")).toHaveValue("");

  await page.reload();
  await expect(page.getByText("ends with …7Q9z")).toBeVisible();
  expect(await page.content()).not.toContain(secret);

  await page.getByRole("button", { name: "Test" }).click();
  await expect(page.getByText("Live AI calls are turned off on this server.")).toBeVisible();

  await page.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No keys saved.")).toBeVisible();
});
