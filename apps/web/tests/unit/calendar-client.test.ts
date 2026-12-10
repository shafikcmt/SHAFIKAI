import { createCalendarClient, localIso } from "@shafik/api-client";
import { describe, expect, it, vi } from "vitest";

describe("localIso", () => {
  it("keeps the local wall time and adds the UTC offset", () => {
    const date = new Date(2026, 11, 11, 9, 5);
    const iso = localIso(date);
    expect(iso.startsWith("2026-12-11T09:05:00")).toBe(true);
    expect(iso).toMatch(/[+-]\d{2}:\d{2}$/);
    expect(new Date(iso).getTime()).toBe(date.getTime());
  });
});

describe("calendar client", () => {
  it("posts a new event with the CSRF token", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "e1" }), { status: 201 }));
    const client = createCalendarClient({ fetchImpl, cookieHeader: "csrftoken=abc" });
    const input = { title: "Visit", start: "2026-12-11T10:00:00+06:00", end: "2026-12-11T11:00:00+06:00" };
    await client.createEvent("ws1", input);
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/workspaces/ws1/calendar/events/");
    expect(JSON.parse(init.body)).toEqual(input);
    expect(init.headers["X-CSRFToken"]).toBe("abc");
  });
});
