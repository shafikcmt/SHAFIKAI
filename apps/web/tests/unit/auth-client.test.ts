import { ApiError, createClient, readCookie } from "@shafik/api-client";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("auth client", () => {
  it("sends the CSRF token on unsafe methods and forwards cookies server-side", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(jsonResponse({ user: {}, workspaces: [] }));
    const api = createClient({ baseUrl: "http://api:8000", fetchImpl, cookieHeader: "sessionid=abc; csrftoken=tok123" });
    await api.login({ email: "a@example.com", password: "x" });
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe("http://api:8000/api/auth/login/");
    expect(init.method).toBe("POST");
    expect(init.headers["X-CSRFToken"]).toBe("tok123");
    expect(init.headers.Cookie).toContain("sessionid=abc");
    expect(JSON.parse(init.body)).toEqual({ email: "a@example.com", password: "x" });
  });

  it("does not send a CSRF header on GET", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(jsonResponse({ user: {}, workspaces: [] }));
    await createClient({ fetchImpl, cookieHeader: "csrftoken=tok" }).me();
    expect(fetchImpl.mock.calls[0][1].headers["X-CSRFToken"]).toBeUndefined();
  });

  it("turns DRF errors into ApiError with field messages", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      jsonResponse({ email: ["An account with this email already exists."] }, 400),
    );
    const err = await createClient({ fetchImpl })
      .signup({ name: "A", email: "a@example.com", password: "x" })
      .catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.fieldErrors).toEqual({ email: "An account with this email already exists." });
    expect(err.message).toBe("An account with this email already exists.");
  });

  it("returns undefined for 204", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    await expect(createClient({ fetchImpl }).logout()).resolves.toBeUndefined();
  });

  it("reads cookies", () => {
    expect(readCookie("csrftoken", "a=1; csrftoken=x%3Dy; b=2")).toBe("x=y");
    expect(readCookie("missing", "a=1")).toBeUndefined();
  });
});
