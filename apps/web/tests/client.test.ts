import { describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch, formatErrors, resetCsrfCache } from "@/lib/client";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("apiFetch", () => {
  it("sends the CSRF header on POST with credentials", async () => {
    resetCsrfCache();
    const f = vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: "tok" }))
      .mockResolvedValueOnce(json({ ok: true }));
    await apiFetch("/api/auth/login/", { method: "POST", body: { a: 1 } }, f as unknown as typeof fetch);
    const [, init] = f.mock.calls[1];
    expect(init.headers["X-CSRFToken"]).toBe("tok");
    expect(init.credentials).toBe("include");
  });
  it("throws ApiError and formats field errors", async () => {
    resetCsrfCache();
    const f = vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: "t" }))
      .mockResolvedValueOnce(json({ password: ["Too short."] }, 400));
    const err = await apiFetch("/x", { method: "POST" }, f as unknown as typeof fetch).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(formatErrors(err)).toBe("Too short.");
  });
  it("shows the server message for plan limits instead of a generic rate-limit text", () => {
    const e = new ApiError(429, { detail: "Daily message limit reached.", code: "limit_exceeded" });
    expect(formatErrors(e)).toBe("Daily message limit reached.");
  });
  it("gives a clear rate-limit message", () => {
    expect(formatErrors(new ApiError(429, {}))).toMatch(/Too many attempts/);
  });
});
