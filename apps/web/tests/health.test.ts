import { describe, expect, it, vi } from "vitest";

import { fetchHealth, parseHealth } from "@/lib/health";

describe("parseHealth", () => {
  it("maps an ok payload", () => {
    expect(parseHealth({ status: "ok", db: "ok", redis: "ok" })).toEqual({
      state: "ok",
      db: "ok",
      redis: "ok",
    });
  });

  it("marks a degraded payload", () => {
    expect(parseHealth({ status: "degraded", db: "ok", redis: "error" }).state).toBe("degraded");
  });

  it("treats garbage as unreachable", () => {
    expect(parseHealth(null).state).toBe("unreachable");
  });
});

describe("fetchHealth", () => {
  it("returns unreachable when fetch throws", async () => {
    const failing = vi.fn().mockRejectedValue(new Error("down"));
    expect((await fetchHealth(failing as unknown as typeof fetch)).state).toBe("unreachable");
  });

  it("returns ok from a good response", async () => {
    const good = vi.fn().mockResolvedValue({ json: async () => ({ status: "ok", db: "ok", redis: "ok" }) });
    expect((await fetchHealth(good as unknown as typeof fetch)).state).toBe("ok");
  });
});
