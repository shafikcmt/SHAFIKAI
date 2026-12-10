import { expect, test, type Page } from "@playwright/test";

async function signUp(page: Page, name: string) {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(`e2e-skill-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
}

test("create a skill, test it, then start it from chat", async ({ page }) => {
  await signUp(page, "Skill User");
  await page.getByRole("link", { name: "Skills" }).click();
  await expect(page.getByText("No skills yet.", { exact: false })).toBeVisible();

  await page.getByRole("button", { name: "New skill" }).click();
  await page.getByLabel("Skill name").fill("Supplier check");
  await page.getByLabel("Trigger phrases").fill("check supplier");
  await page.getByLabel("Steps").fill("1. Search notes for the supplier.\n2. Reply with a summary.");
  await page.getByLabel("Save a note").check();
  await page.getByRole("button", { name: "Save changes" }).click();
  const list = page.getByRole("list", { name: "Skills" });
  await expect(list).toContainText("Supplier check");
  await expect(list).toContainText("“check supplier”");

  // Test run: the write tool only reports what it would ask, nothing is saved.
  await list.getByRole("button", { name: "Test run" }).click();
  await page.getByLabel("Example request (optional)").fill('[tool:save_note {"title": "Rahman Textiles"}]');
  await page.getByRole("button", { name: "Run test" }).click();
  const result = page.getByRole("region", { name: "Test result" });
  await expect(result).toContainText("Test run: would ask the user to approve");

  // The trigger phrase starts the skill in chat.
  await page.getByRole("link", { name: "Chat", exact: true }).click();
  await page.getByLabel("Ask your assistant anything…").fill("please check supplier Rahman");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator('[data-role="assistant"][data-status="complete"]')).toContainText("Skill: Supplier check");
});

test("upload a document and add a sample reply", async ({ page }) => {
  await signUp(page, "Knowledge User");
  await page.getByRole("link", { name: "Skills" }).click();
  await page.getByLabel("Upload a file").setInputFiles({
    name: "price-list.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Cotton yarn 30s: 410 BDT per kg"),
  });
  const docs = page.getByRole("list", { name: "Knowledge base" });
  await expect(docs).toContainText("price-list.txt");
  await expect(docs).toContainText("Parts: 1");

  await page.getByLabel("Situation").fill("Buyer asks for shipment date");
  await page.getByLabel("Your reply").fill("Dear Sir, the shipment is on track for next week.");
  await page.getByRole("button", { name: "Add example" }).click();
  await expect(page.getByRole("list", { name: "Teach by example" })).toContainText("shipment is on track");

  await page.reload();
  await expect(docs).toContainText("price-list.txt");
});
