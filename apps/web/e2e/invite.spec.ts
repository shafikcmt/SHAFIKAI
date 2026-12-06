import { expect, test } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
// Run only against an API started with REGISTRATION_MODE=invite and one invite created with
// `manage.py create_invite`. Provide INVITE_EMAIL / INVITE_CODE.
test.skip(!process.env.INVITE_CODE, "needs an invite-only API and INVITE_EMAIL/INVITE_CODE");

test("invite-only: uninvited signup is refused by the server, invited signup works once", async ({ page, request }) => {
  const email = process.env.INVITE_EMAIL!;
  const code = process.env.INVITE_CODE!;
  const password = "Str0ng-e2e-passphrase-9";

  // Direct API call without a code is refused server-side (the UI is not the control).
  const csrf = (await (await request.get(`${API}/api/auth/csrf/`)).json()).csrfToken;
  const raw = await request.post(`${API}/api/auth/signup/`, {
    headers: { "X-CSRFToken": csrf, Referer: "http://127.0.0.1:3000/" },
    data: { email: "uninvited@example.com", password },
  });
  expect(raw.status()).toBe(403);

  await page.goto("/signup");
  await expect(page.getByLabel("Invite code")).toBeVisible();
  await page.getByLabel("Invite code").fill("wrong-code");
  await page.getByLabel("Name").fill("Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page.locator("p[role=alert]")).toContainText("valid invite");

  await page.getByLabel("Invite code").fill(code);
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
});
