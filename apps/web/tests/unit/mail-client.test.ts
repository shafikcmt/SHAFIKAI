import { ApiError, createMailClient } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

import { fill } from "@/components/mail/inbox-summary";

const ok = (body: unknown, status = 200) => vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));

describe("mail AI calls", () => {
  it("asks for a summary in the chosen language", async () => {
    const fetchImpl = ok({ summary: "২টি মেইল", count: 2, unread_only: true });
    const client = createMailClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    const res = await client.summarize("ws1", "bn");
    expect(res.count).toBe(2);
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/mail/summary/");
    expect(JSON.parse(init.body)).toEqual({ language: "bn" });
    expect(init.headers["X-CSRFToken"]).toBe("abc");
  });

  it("filters important mail", async () => {
    const fetchImpl = ok([]);
    await createMailClient({ fetchImpl }).messages("ws1", { important: true, q: "invoice" });
    expect(fetchImpl.mock.calls[0][0]).toBe("/api/workspaces/ws1/mail/messages/?q=invoice&important=1");
  });

  it("sends the reviewed draft fields", async () => {
    const fetchImpl = ok({ id: "d1", status: "sent" });
    const input = { to: "buyer@example.com", cc: "", subject: "Re: Hi", body: "Thanks" };
    await createMailClient({ fetchImpl }).sendDraft("ws1", "d1", input);
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/mail/drafts/d1/send/");
    expect(JSON.parse(init.body)).toEqual(input);
  });

  it("shows the server's reason when mail AI is refused", async () => {
    const fetchImpl = ok({ detail: "Mail AI needs a private model.", code: "private_model_required" }, 409);
    const err = await createMailClient({ fetchImpl })
      .draftReply("ws1", "m1")
      .catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toContain("private model");
  });
});

describe("connect", () => {
  it("asks for the chosen provider", async () => {
    const fetchImpl = ok({ url: "https://login.microsoftonline.com/common/oauth2/v2.0/authorize?x=1" });
    await createMailClient({ fetchImpl }).connect("ws1", "outlook");
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/mail/connect/");
    expect(JSON.parse(init.body)).toEqual({ provider: "outlook" });
  });
});

describe("imap", () => {
  it("posts the address, app password and servers", async () => {
    const fetchImpl = ok({ id: "b1", provider: "imap" }, 201);
    const input = { email: "me@yahoo.com", password: "abcd efgh", smtp_port: 465 };
    await createMailClient({ fetchImpl }).connectImap("ws1", input);
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/mail/imap/");
    expect(JSON.parse(init.body)).toEqual(input);
  });
});

describe("fill", () => {
  it("replaces every placeholder", () => {
    expect(fill("{used} of {limit}", { used: 3, limit: 30 })).toBe("3 of 30");
  });
});
