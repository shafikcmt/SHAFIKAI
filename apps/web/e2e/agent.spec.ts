import { expect, test } from "@playwright/test";

test("agent asks approval for a reminder, memory is proposed then saved, persona applies", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Dee");
  await page.getByLabel("Email").fill(`agent-${Date.now()}@example.com`);
  await page.getByLabel(/^Password/).fill("Str0ng-e2e-passphrase-3");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  // persona
  await page.getByRole("link", { name: "Agent", exact: true }).click();
  await page.locator("input[name=name]:visible").fill("Nora");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("status")).toHaveText("Saved.");

  // write action needs approval
  await page.getByRole("link", { name: "Chat" }).click();
  await page.getByLabel("Message").fill("remind me to call mom");
  await page.getByRole("button", { name: "Send" }).click();
  const pending = page.getByRole("list", { name: "Pending approvals" });
  await expect(pending).toContainText("Create reminder: call mom");
  await pending.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByTestId("messages")).toContainText("Done: reminder_create");
  await expect(pending).toHaveCount(0);

  // agent proposes a memory; user saves it
  await page.getByLabel("Message").fill("remember that I love mangoes");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("messages")).toContainText("[Nora|en]");
  await page.getByRole("link", { name: "Memory" }).click();
  const suggested = page.getByRole("region", { name: "Suggested memories" });
  await expect(suggested).toContainText("I love mangoes");
  await suggested.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("list", { name: "Saved memories" })).toContainText("I love mangoes");
});
