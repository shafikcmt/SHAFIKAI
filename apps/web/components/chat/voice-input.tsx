"use client";

import { ApiError, createVoiceClient, type PersonaVoice } from "@shafik/api-client";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { t, type Locale } from "@/lib/i18n";

const api = createVoiceClient();
const MAX_SECONDS = 60;

/** Pick a recording format the browser supports (Safari records mp4, others webm/ogg). */
function recorderType(): string | undefined {
  const types = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  return types.find(
    (type) =>
      typeof MediaRecorder !== "undefined" &&
      MediaRecorder.isTypeSupported(type),
  );
}

/**
 * Push-to-talk: one tap starts, the next tap stops (or it stops by itself after a minute).
 * The microphone is open only while the red indicator shows; nothing records in the background.
 * The text goes into the message box so the user can check it before sending.
 */
export function VoiceInput({
  locale,
  workspaceId,
  disabled,
  onText,
  onError,
}: {
  locale: Locale;
  workspaceId: string;
  disabled: boolean;
  onText: (text: string) => void;
  onError: (message: string) => void;
}) {
  const [state, setState] = useState<"idle" | "recording" | "working">("idle");
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const started = useRef(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(
    () => () => {
      // Leaving the page always releases the microphone.
      if (timer.current) clearInterval(timer.current);
      recorder.current?.stream.getTracks().forEach((track) => track.stop());
    },
    [],
  );

  const supported =
    typeof window !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    Boolean(recorderType());

  async function start() {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      onError(t(locale, "micBlocked"));
      return;
    }
    const chunks: Blob[] = [];
    const rec = new MediaRecorder(stream, { mimeType: recorderType() });
    rec.ondataavailable = (e) => {
      if (e.data.size) chunks.push(e.data);
    };
    rec.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      if (timer.current) clearInterval(timer.current);
      const duration = Date.now() - started.current;
      setState("working");
      try {
        const { text } = await api.transcribe(
          workspaceId,
          new Blob(chunks, { type: rec.mimeType }),
          duration,
        );
        if (text) onText(text);
        else onError(t(locale, "voiceEmpty"));
      } catch (err) {
        onError(
          err instanceof ApiError ? err.message : t(locale, "genericError"),
        );
      } finally {
        setState("idle");
      }
    };
    recorder.current = rec;
    started.current = Date.now();
    setSeconds(0);
    rec.start();
    setState("recording");
    timer.current = setInterval(() => {
      const elapsed = Math.floor((Date.now() - started.current) / 1000);
      setSeconds(elapsed);
      if (elapsed >= MAX_SECONDS) rec.stop();
    }, 250);
  }

  function stop() {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }

  if (!supported) return null;

  if (state === "recording") {
    return (
      <Button
        type="button"
        variant="outline"
        onClick={stop}
        aria-label={t(locale, "stopListening")}
        className="gap-2 border-danger text-danger"
      >
        <span
          className="h-2.5 w-2.5 animate-pulse rounded-full bg-danger"
          aria-hidden
        />
        <span aria-live="polite">
          {t(locale, "listening")} 0:{String(seconds).padStart(2, "0")}
        </span>
      </Button>
    );
  }
  return (
    <Button
      type="button"
      variant="outline"
      disabled={disabled || state === "working"}
      onClick={start}
      aria-label={t(locale, "speak")}
      title={t(locale, "speakHint")}
    >
      {state === "working" ? t(locale, "working") : t(locale, "speak")}
    </Button>
  );
}

/** Read a reply aloud with the browser's own voices (free, nothing leaves the device). */
/** Speed and pitch for each read-aloud style chosen on the assistant page. */
export const VOICE_STYLES: Record<PersonaVoice, { rate: number; pitch: number }> = {
  default: { rate: 1, pitch: 1 },
  calm: { rate: 0.9, pitch: 0.9 },
  bright: { rate: 1.1, pitch: 1.15 },
};

export function speak(text: string, style: PersonaVoice = "default") {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const plain = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[*_#>`[\]()]/g, " ")
    .replace(/https?:\/\/\S+/g, " ")
    .slice(0, 1500);
  const utterance = new SpeechSynthesisUtterance(plain);
  utterance.lang = /[ঀ-৿]/.test(plain) ? "bn-BD" : "en-US";
  const { rate, pitch } = VOICE_STYLES[style] ?? VOICE_STYLES.default;
  utterance.rate = rate;
  utterance.pitch = pitch;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}
