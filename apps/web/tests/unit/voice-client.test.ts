import { createVoiceClient } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

describe("voice client", () => {
  it("uploads the recording as multipart with its length and the CSRF token", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(new Response(JSON.stringify({ text: "hi", seconds: 3 }), { status: 200 }));
    const client = createVoiceClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    const res = await client.transcribe("ws1", new Blob(["x"], { type: "audio/webm" }), 2600.4, "bn");
    expect(res.text).toBe("hi");
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/voice/transcribe/");
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.body.get("duration_ms")).toBe("2600");
    expect(init.body.get("language")).toBe("bn");
    expect(init.headers["X-CSRFToken"]).toBe("abc");
    expect(init.headers["Content-Type"]).toBeUndefined();
  });
});
