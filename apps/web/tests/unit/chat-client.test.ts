import { ApiError, createChatClient, parseSse, type StreamEvent } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

function sseResponse(parts: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      parts.forEach((p) => controller.enqueue(encoder.encode(p)));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

describe("parseSse", () => {
  it("returns complete events and keeps the partial tail", () => {
    const { events, rest } = parseSse('event: delta\ndata: {"text":"Hi"}\n\nevent: delta\ndata: {"te');
    expect(events).toEqual([{ event: "delta", data: { text: "Hi" } }]);
    expect(rest).toBe('event: delta\ndata: {"te');
  });

  it("skips malformed blocks", () => {
    expect(parseSse("event: delta\ndata: {oops\n\n").events).toEqual([]);
  });
});

describe("streamMessage", () => {
  it("emits events even when chunks split an event", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      sseResponse([
        'event: start\ndata: {"assistant_message_id":"a1","model":"mock-small","user_message":{"id":"u1"}}\n\nevent: del',
        'ta\ndata: {"text":"Hello"}\n\nevent: delta\ndata: {"text":" world"}\n\n',
        'event: done\ndata: {"message":{"id":"a1","status":"complete"}}\n\n',
      ]),
    );
    const client = createChatClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    const seen: StreamEvent[] = [];
    await client.streamMessage("ws1", "c1", "hi", (e) => seen.push(e));
    expect(seen.map((e) => e.event)).toEqual(["start", "delta", "delta", "done"]);
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/conversations/c1/messages/");
    expect(init.headers["X-CSRFToken"]).toBe("abc");
    expect(JSON.parse(init.body)).toEqual({ content: "hi" });
  });

  it("throws ApiError with the server message on a limit error", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "You have reached today's AI usage limit.", code: "limit_exceeded" }), {
        status: 429,
      }),
    );
    const client = createChatClient({ fetchImpl });
    const err = await client.streamMessage("ws1", "c1", "hi", () => {}).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(429);
    expect(err.message).toContain("usage limit");
  });
});
