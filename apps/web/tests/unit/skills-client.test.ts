import { ApiError, createSkillsClient } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

describe("uploadDocument", () => {
  it("posts multipart form data with the CSRF token and no JSON content type", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "d1", title: "terms.txt", kind: "txt" }), { status: 201 }),
    );
    const client = createSkillsClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    const doc = await client.uploadDocument("ws1", new File(["hello"], "terms.txt"));
    expect(doc.id).toBe("d1");
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/knowledge/");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.headers["X-CSRFToken"]).toBe("abc");
    expect(init.headers["Content-Type"]).toBeUndefined();
  });

  it("raises the server's message for a refused file", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Your plan allows 5 knowledge documents.", code: "plan_limit" }), {
        status: 403,
      }),
    );
    const client = createSkillsClient({ fetchImpl });
    const err = await client.uploadDocument("ws1", new File(["x"], "a.txt")).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(403);
    expect((err as ApiError).message).toContain("Your plan allows 5");
  });
});

describe("skill calls", () => {
  it("sends the test-run input", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "complete", reply: "ok", log: [], stop_reason: "" }), { status: 200 }),
    );
    const client = createSkillsClient({ fetchImpl });
    const res = await client.testRun("ws1", "s1", "check Rahman");
    expect(res.reply).toBe("ok");
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/skills/s1/test-run/");
    expect(JSON.parse(init.body)).toEqual({ input: "check Rahman" });
  });
});
