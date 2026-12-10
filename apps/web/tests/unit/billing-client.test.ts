import { createBillingClient, formatMoney } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

describe("formatMoney", () => {
  it("formats integer minor units without floats leaking", () => {
    expect(formatMoney(99900, "BDT")).toContain("999");
    expect(formatMoney(900, "USD")).toBe("$9");
    expect(formatMoney(1999, "USD")).toBe("$19.99");
  });
});

describe("checkout", () => {
  it("posts the price id and returns the provider URL", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ url: "https://sandbox.example/pay" }), { status: 200 }));
    const client = createBillingClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    expect((await client.checkout("ws1", "p1")).url).toBe("https://sandbox.example/pay");
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/billing/checkout/");
    expect(JSON.parse(init.body)).toEqual({ price_id: "p1" });
    expect(init.headers["X-CSRFToken"]).toBe("abc");
  });
});
