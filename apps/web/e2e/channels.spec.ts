import { expect, test } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const SECRET = process.env.TELEGRAM_WEBHOOK_SECRET ?? "dev-only-telegram-secret";

test("link Telegram with a one-time code, chat from Telegram, see it in the app, unlink", async ({ page, request }) => {
  const tgUser = Date.now();
  let updateId = tgUser * 10;
  const send = (text: string) =>
    request.post(`${API}/api/channels/telegram/webhook/`, {
      headers: { "X-Telegram-Bot-Api-Secret-Token": SECRET },
      data: {
        update_id: ++updateId,
        message: { text, chat: { id: tgUser, type: "private" }, from: { id: tgUser, is_bot: false, username: "e2e_tg" } },
      },
    });

  await page.goto("/signup");
  await page.getByLabel("Name").fill("Hana");
  await page.getByLabel("Email").fill(`tg-${Date.now()}@example.com`);
  await page.getByLabel(/^Password/).fill("Str0ng-e2e-passphrase-6");
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  await page.getByRole("link", { name: "Channels" }).click();
  await expect(page.getByLabel("Linked Telegram accounts")).toContainText("No Telegram account linked");
  await page.getByRole("button", { name: "Generate link code" }).click();
  const shown = (await page.getByTestId("link-code").textContent()) ?? "";
  const code = shown.replace("/link", "").trim();
  expect(code).toMatch(/^[A-Z2-9]{8}$/);

  // wrong secret is rejected; the right one links the account
  const bad = await request.post(`${API}/api/channels/telegram/webhook/`, {
    headers: { "X-Telegram-Bot-Api-Secret-Token": "wrong" },
    data: { update_id: 1, message: {} },
  });
  expect(bad.status()).toBe(403);
  expect((await send(`/link ${code}`)).ok()).toBeTruthy();

  await page.reload();
  await expect(page.getByLabel("Linked Telegram accounts")).toContainText("@e2e_tg");

  // chat from Telegram appears as an agent conversation in the app
  expect((await send("hello from my phone")).ok()).toBeTruthy();
  await page.getByRole("link", { name: "Chat" }).click();
  await page.getByRole("button", { name: "Telegram", exact: true }).click();
  await expect(page.getByTestId("messages")).toContainText("hello from my phone");

  await page.getByRole("link", { name: "Channels" }).click();
  await page.getByRole("button", { name: "Unlink" }).click();
  await expect(page.getByLabel("Linked Telegram accounts")).toContainText("No Telegram account linked");
});
