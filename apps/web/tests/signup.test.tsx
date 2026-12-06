import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import SignupPage from "@/app/signup/page";
import { resetCsrfCache } from "@/lib/client";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

function mockRegistration(body: unknown, ok = true) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => body, headers: new Headers() })),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  resetCsrfCache();
});

describe("SignupPage", () => {
  it("asks for an invite code when registration is invite-only", async () => {
    mockRegistration({ mode: "invite" });
    render(<SignupPage />);
    expect(await screen.findByLabelText("Invite code")).toBeInTheDocument();
  });
  it("hides the invite field when registration is open", async () => {
    mockRegistration({ mode: "open" });
    render(<SignupPage />);
    await screen.findByLabelText("Email");
    expect(screen.queryByLabelText("Invite code")).not.toBeInTheDocument();
  });
  it("fails closed (asks for a code) if the mode cannot be fetched", async () => {
    mockRegistration({}, false);
    render(<SignupPage />);
    await waitFor(() => expect(screen.getByLabelText("Invite code")).toBeInTheDocument());
  });
});
