"use client";

import { useRef, useState } from "react";

import { apiForm, formatErrors } from "@/lib/client";
import { PushToTalkRecorder } from "@/lib/voice";

type State = "idle" | "recording" | "transcribing";

/** Hold the button to talk. Release to send. Nothing is recorded while the button is up. */
export function PushToTalk({
  workspaceId,
  language,
  onTranscript,
  onError,
}: {
  workspaceId: string;
  language: "en" | "bn";
  onTranscript: (text: string) => void;
  onError: (message: string) => void;
}) {
  const recorder = useRef(new PushToTalkRecorder());
  const [state, setState] = useState<State>("idle");

  async function begin() {
    if (state !== "idle") return;
    try {
      await recorder.current.start((r) => upload(r));
      setState("recording");
    } catch {
      onError("Microphone access was denied or is unavailable.");
      setState("idle");
    }
  }

  async function end() {
    const rec = await recorder.current.stop();
    if (rec) await upload(rec);
    else setState("idle");
  }

  async function upload(rec: { blob: Blob; durationSeconds: number }) {
    setState("transcribing");
    try {
      const form = new FormData();
      form.append("audio", rec.blob, "speech.webm");
      form.append("language", language);
      form.append("duration", String(rec.durationSeconds));
      const out = await apiForm<{ text: string }>(`/api/workspaces/${workspaceId}/voice/transcribe/`, form);
      onTranscript(out.text);
    } catch (err) {
      onError(formatErrors(err));
    } finally {
      setState("idle");
    }
  }

  return (
    <div className="flex shrink-0 items-center gap-2">
      <button
        type="button"
        aria-label="Hold to talk"
        aria-pressed={state === "recording"}
        disabled={state === "transcribing"}
        onPointerDown={(e) => {
          // Capture the pointer so the release is delivered even if the pointer drifts off the button.
          e.currentTarget.setPointerCapture?.(e.pointerId);
          begin();
        }}
        onPointerUp={end}
        onPointerCancel={() => state === "recording" && end()}
        onKeyDown={(e) => {
          if ((e.key === " " || e.key === "Enter") && !e.repeat) {
            e.preventDefault();
            begin();
          }
        }}
        onKeyUp={(e) => {
          if (e.key === " " || e.key === "Enter") end();
        }}
        className={`shrink-0 whitespace-nowrap rounded border px-3 py-2 ${state === "recording" ? "border-red-600 bg-red-50" : "border-zinc-300"}`}
      >
        🎤 Hold to talk
      </button>
      <span role="status" aria-live="polite" data-testid="mic-status" className="whitespace-nowrap text-sm">
        {state === "recording" && (
          <span className="flex items-center gap-1 text-red-700">
            <span aria-hidden className="inline-block h-2 w-2 animate-pulse rounded-full bg-red-600" />
            Recording… release to send
          </span>
        )}
        {state === "transcribing" && <span className="text-zinc-600">Transcribing…</span>}
      </span>
    </div>
  );
}
