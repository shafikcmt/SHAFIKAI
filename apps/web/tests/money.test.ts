import { describe, expect, it } from "vitest";

import { formatMoney } from "@/lib/money";

describe("formatMoney", () => {
  it("formats integer minor units", () => {
    expect(formatMoney(49900, "BDT")).toBe("৳499.00");
    expect(formatMoney(1499, "USD")).toBe("$14.99");
    expect(formatMoney(0, "USD")).toBe("$0.00");
  });
});
