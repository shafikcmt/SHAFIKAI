import { spawn } from "node:child_process";
import { createInterface } from "node:readline";

import { expect, test } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const PROBE = process.env.LOGIN_PROBE_BIN; // built from apps/desktop/core/examples/login_probe.rs
const WEB = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3000";

test.skip(!PROBE, "set LOGIN_PROBE_BIN to the compiled login_probe example");

// Real Rust PKCE + real loopback listener + real browser redirect + real API. Nothing is mocked.
test("real loopback listener receives the browser redirect and the code redeems exactly once", async ({ page, request }) => {
  const child = spawn(PROBE!, [WEB]);
  const rl = createInterface({ input: child.stdout });
  const lines: string[] = [];
  rl.on("line", (l) => lines.push(l));
  const next = async (n: number) => {
    await expect.poll(() => lines.length, { timeout: 30_000 }).toBeGreaterThan(n);
    return JSON.parse(lines[n]);
  };
  try {
    const { url, verifier } = await next(0);

    const email = `real-${Date.now()}@example.com`;
    const password = "Str0ng-e2e-passphrase-8";
    await page.goto("/signup");
    await page.getByLabel("Name").fill("Real");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel(/^Password/).fill(password);
    await page.getByRole("button", { name: "Sign up" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);

    await page.goto(url);
    await page.getByRole("button", { name: "Allow" }).click();
    // The browser lands on the Rust listener's own response page.
    await expect(page.getByText("Signed in. You can close this tab")).toBeVisible();

    const { code } = await next(1);
    expect(code).toBeTruthy();

    const wrong = await request.post(`${API}/api/desktop/token/`, { data: { code, code_verifier: "x".repeat(60) } });
    expect(wrong.status()).toBe(400); // wrong verifier burns the code
    const retry = await request.post(`${API}/api/desktop/token/`, { data: { code, code_verifier: verifier } });
    expect(retry.status()).toBe(400);
  } finally {
    child.kill();
  }

  // Second login attempt: right verifier succeeds once and only once.
  const child2 = spawn(PROBE!, [WEB]);
  const rl2 = createInterface({ input: child2.stdout });
  const l2: string[] = [];
  rl2.on("line", (l) => l2.push(l));
  try {
    await expect.poll(() => l2.length).toBeGreaterThan(0);
    const { url, verifier } = JSON.parse(l2[0]);
    await page.goto(url);
    await page.getByRole("button", { name: "Allow" }).click();
    await expect(page.getByText("Signed in. You can close this tab")).toBeVisible();
    await expect.poll(() => l2.length).toBeGreaterThan(1);
    const { code } = JSON.parse(l2[1]);
    const ok = await request.post(`${API}/api/desktop/token/`, { data: { code, code_verifier: verifier, device_name: "Probe PC" } });
    expect(ok.status()).toBe(201);
    const again = await request.post(`${API}/api/desktop/token/`, { data: { code, code_verifier: verifier } });
    expect(again.status()).toBe(400);
    const me = await request.get(`${API}/api/desktop/me/`, { headers: { Authorization: `Bearer ${(await ok.json()).token}` } });
    expect(me.ok()).toBeTruthy();
  } finally {
    child2.kill();
  }
});
