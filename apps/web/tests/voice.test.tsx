import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PushToTalk } from "@/components/push-to-talk";
import { resetCsrfCache } from "@/lib/client";
import { detectLanguage, formatMinutes } from "@/lib/voice";

class FakeRecorder {
  static instances: FakeRecorder[] = [];
  state = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(public stream: MediaStream) {
    FakeRecorder.instances.push(this);
  }
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["voice"]) });
    this.onstop?.();
  }
}

const trackStop = vi.fn();
const getUserMedia = vi.fn();

beforeEach(() => {
  resetCsrfCache();
  FakeRecorder.instances = [];
  trackStop.mockReset();
  getUserMedia.mockReset().mockResolvedValue({ getTracks: () => [{ stop: trackStop }] });
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});
afterEach(() => vi.unstubAllGlobals());

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "content-type": "application/json" } });

describe("PushToTalk", () => {
  it("does not touch the microphone until the button is pressed (no always-on recording)", () => {
    render(<PushToTalk workspaceId="w" language="en" onTranscript={vi.fn()} onError={vi.fn()} />);
    expect(getUserMedia).not.toHaveBeenCalled();
    expect(screen.getByTestId("mic-status")).toBeEmptyDOMElement();
  });

  it("shows the recording indicator while held, then stops every track and uploads on release", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: "t" }))
      .mockResolvedValueOnce(json({ text: "hello bangla", language: "bn", seconds: 2 }));
    vi.stubGlobal("fetch", fetchMock);
    const onTranscript = vi.fn();
    render(<PushToTalk workspaceId="w1" language="bn" onTranscript={onTranscript} onError={vi.fn()} />);
    const btn = screen.getByRole("button", { name: "Hold to talk" });

    await act(async () => {
      fireEvent.pointerDown(btn);
    });
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("mic-status")).toHaveTextContent("Recording");
    expect(trackStop).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.pointerUp(btn);
    });
    expect(trackStop).toHaveBeenCalledTimes(1); // microphone released immediately
    await waitFor(() => expect(onTranscript).toHaveBeenCalledWith("hello bangla"));
    expect(screen.getByTestId("mic-status")).toBeEmptyDOMElement();

    const [url, init] = fetchMock.mock.calls[1];
    expect(String(url)).toContain("/api/workspaces/w1/voice/transcribe/");
    const form = init.body as FormData;
    expect(form.get("language")).toBe("bn");
    expect(init.headers["X-CSRFToken"]).toBe("t");
  });

  it("reports a denied microphone without showing a recording indicator", async () => {
    getUserMedia.mockRejectedValueOnce(new DOMException("denied", "NotAllowedError"));
    const onError = vi.fn();
    render(<PushToTalk workspaceId="w" language="en" onTranscript={vi.fn()} onError={onError} />);
    await act(async () => {
      fireEvent.pointerDown(screen.getByRole("button", { name: "Hold to talk" }));
    });
    expect(onError).toHaveBeenCalledWith(expect.stringMatching(/Microphone/));
    expect(screen.getByTestId("mic-status")).toBeEmptyDOMElement();
  });

  it("surfaces the plan limit message from the server", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json({ csrfToken: "t" }))
        .mockResolvedValueOnce(json({ detail: "Monthly voice minutes used up.", code: "limit_exceeded" }, 429)),
    );
    const onError = vi.fn();
    render(<PushToTalk workspaceId="w" language="en" onTranscript={vi.fn()} onError={onError} />);
    const btn = screen.getByRole("button", { name: "Hold to talk" });
    await act(async () => {
      fireEvent.pointerDown(btn);
    });
    await act(async () => {
      fireEvent.pointerUp(btn);
    });
    await waitFor(() => expect(onError).toHaveBeenCalled());
    expect(onError.mock.calls[0][0]).toBe("Monthly voice minutes used up.");
  });
});

describe("voice helpers", () => {
  it("detects Bangla text", () => {
    expect(detectLanguage("শুভ সকাল")).toBe("bn");
    expect(detectLanguage("good morning")).toBe("en");
    expect(formatMinutes(90)).toBe("1.5");
  });
});
