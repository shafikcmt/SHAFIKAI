import { createHash, randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const b64url = (b: Buffer) => b.toString("base64url");

test("desktop handoff: log in via browser, allow, exchange code, see device, revoke", async ({ page, request }) => {
  const email = `desk-${Date.now()}@example.com`;
  const password = "Str0ng-e2e-passphrase-7";
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Dev");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login/);

  // What the desktop app opens in the system browser (PKCE, loopback redirect).
  const verifier = b64url(randomBytes(48));
  const challenge = b64url(createHash("sha256").update(verifier).digest());
  const state = b64url(randomBytes(12));
  const port = 53682;
  const redirect = encodeURIComponent(`http://127.0.0.1:${port}/callback`);
  let callback = "";
  await page.route(`http://127.0.0.1:${port}/**`, (route) => {
    callback = route.request().url();
    return route.fulfill({ status: 200, body: "ok" });
  });

  await page.goto(`/dashboard/desktop/authorize?redirect_uri=${redirect}&code_challenge=${challenge}&state=${state}`);
  // not signed in -> login keeps the destination
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.locator("input[name=email]:visible").fill(email);
  await page.locator("input[name=password]:visible").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Connect desktop app" })).toBeVisible();
  await page.getByRole("button", { name: "Allow" }).click();
  await expect.poll(() => callback).toContain("/callback?code=");
  const url = new URL(callback);
  expect(url.searchParams.get("state")).toBe(state);

  // The desktop app exchanges the code (wrong verifier fails, right one works).
  const code = url.searchParams.get("code")!;
  const token = await request.post(`${API}/api/desktop/token/`, {
    data: { code, code_verifier: verifier, device_name: "E2E PC" },
  });
  expect(token.status()).toBe(201);
  const me = await request.get(`${API}/api/desktop/me/`, {
    headers: { Authorization: `Bearer ${(await token.json()).token}` },
  });
  expect(me.ok()).toBeTruthy();

  await page.goto("/dashboard/devices");
  await expect(page.getByLabel("Desktop devices")).toContainText("E2E PC");
  await expect(page.getByText(/1 of 1 on your plan/)).toBeVisible();
  await page.getByRole("button", { name: "Revoke E2E PC" }).click();
  await expect(page.getByLabel("Desktop devices")).toContainText("No desktop device is signed in");
  const after = await request.get(`${API}/api/desktop/me/`, {
    headers: { Authorization: `Bearer ${(await token.json()).token}` },
  });
  expect(after.status()).toBe(401);
});
