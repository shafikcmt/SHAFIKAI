import { getHealth } from "@shafik/api-client";

describe("getHealth", () => {
  it("returns the body on 200", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", db: "ok", redis: "ok" }), { status: 200 }),
    );
    const result = await getHealth("http://api:8000/", fetchImpl);
    expect(fetchImpl).toHaveBeenCalledWith("http://api:8000/api/health/", { cache: "no-store" });
    expect(result).toEqual({ reachable: true, health: { status: "ok", db: "ok", redis: "ok" } });
  });

  it("keeps the body on 503", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "degraded", db: "ok", redis: "error" }), { status: 503 }),
    );
    const result = await getHealth("http://api:8000", fetchImpl);
    expect(result.reachable && result.health.redis).toBe("error");
  });

  it("reports network failures", async () => {
    const fetchImpl = vi.fn().mockRejectedValue(new Error("ECONNREFUSED"));
    expect(await getHealth("http://api:8000", fetchImpl)).toEqual({ reachable: false, error: "ECONNREFUSED" });
  });
});
