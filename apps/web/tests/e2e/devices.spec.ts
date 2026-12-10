import { expect, test } from "@playwright/test";

test("desktop app signs in with a code, then is signed out from the web", async ({ page, request }) => {
  // The desktop app starts the sign-in (no login needed) and gets a code and a link.
  const start = await request.post("/api/devices/start/", { data: { name: "Office PC", platform: "windows" } });
  expect(start.status()).toBe(201);
  const flow = await start.json();
  const link = new URL(flow.verification_uri_complete);

  // Not logged in yet: the link goes through login and comes back with the code.
  await page.goto(`${link.pathname}${link.search}`);
  await expect(page).toHaveURL(/\/login\?next=%2Fapp%2Fdevices%3Fcode%3D/);
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Desk User");
  await page.getByLabel("Email").fill(`e2e-desk-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("E2e-Strong-Pass-2026!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await page.goto(`${link.pathname}${link.search}`);

  await expect(page.getByLabel("Device code")).toHaveValue(flow.user_code);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByTestId("device-request")).toContainText("Office PC (Windows) wants to sign in as you.");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Approved. The desktop app will finish signing in by itself.")).toBeVisible();

  // The app polls and gets its token; the token works for chat-side calls.
  const token = await request.post("/api/devices/token/", { data: { device_code: flow.device_code } });
  expect(token.status()).toBe(200);
  const { access_token: accessToken } = await token.json();
  const headers = { Authorization: `Device ${accessToken}` };
  expect((await request.get("/api/devices/self/", { headers })).status()).toBe(200);

  await page.reload();
  const list = page.getByRole("list", { name: "Your devices" });
  await expect(list).toContainText("Office PC");
  await expect(list).toContainText("Signed in");
  await list.getByRole("button", { name: "Sign out" }).click();
  await expect(list).toContainText("Signed out");
  expect((await request.get("/api/devices/self/", { headers })).status()).toBe(401);
});
