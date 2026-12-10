import { expect, test, type Page } from "@playwright/test";

async function signUp(page: Page, name: string) {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(`e2e-pa-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
}

test("rename the assistant and see it on the home page", async ({ page }) => {
  await signUp(page, "Persona User");
  await expect(page.getByTestId("pa-name")).toContainText("Tara");
  await page.getByRole("link", { name: "Your assistant" }).click();
  await page.getByLabel("Assistant name").fill("Mitu");
  await page.getByLabel("Reply language").selectOption("bn");
  await expect(page.getByLabel("Your time zone")).toHaveValue("Asia/Dhaka");
  await page.getByLabel("Your time zone").selectOption("Asia/Riyadh");
  await page.getByLabel("Reading voice").selectOption("calm");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Your time zone")).toHaveValue("Asia/Riyadh");
  await expect(page.getByLabel("Reading voice")).toHaveValue("calm");

  await page.getByLabel("Something your assistant should remember").fill("I take tea without sugar");
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByText("I take tea without sugar")).toBeVisible();

  await page.getByRole("link", { name: "PA home" }).click();
  await expect(page.getByTestId("pa-name")).toContainText("Mitu");

  // The chat greets with the new name, and a starter fills the box without sending.
  await page.getByRole("link", { name: "Chat", exact: true }).click();
  await expect(page.getByTestId("chat-hello")).toHaveText("Hi, I'm Mitu.");
  await page.getByRole("button", { name: "Summarize my inbox" }).click();
  await expect(page.getByLabel("Ask your assistant anything…")).toHaveValue("Summarize my inbox");
  await expect(page.locator('[data-role="user"]')).toHaveCount(0);
});

test("a reminder from chat runs only after approval", async ({ page }) => {
  await signUp(page, "Approval User");
  await page.getByRole("link", { name: "Chat", exact: true }).click();
  const due = new Date(Date.now() + 3 * 3600_000).toISOString().replace(/\.\d+Z$/, "+00:00");
  await page
    .getByLabel("Ask your assistant anything…")
    .fill(`[tool:create_reminder {"text": "Call Rahim", "due_at": "${due}"}]`);
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.locator('[data-role="assistant"][data-status="complete"]')).toBeVisible();
  const step = page.getByRole("list", { name: "Assistant steps" });
  await expect(step).toContainText("Remind you “Call Rahim”");
  await expect(step.getByRole("button", { name: "Approve" })).toBeVisible();

  await page.getByRole("link", { name: "Tasks & reminders" }).click();
  await expect(page.getByText("No reminders.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Approved and done")).toBeVisible();

  await page.reload();
  await expect(page.getByText("Call Rahim")).toBeVisible();
  await expect(page.getByText("Nothing is waiting for you.")).toBeVisible();
});
