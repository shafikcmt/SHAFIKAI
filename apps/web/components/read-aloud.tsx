"use client";

import { useState } from "react";

import { apiBlob, formatErrors } from "@/lib/client";
import { detectLanguage } from "@/lib/voice";

export function ReadAloud({ workspaceId, text, onError }: { workspaceId: string; text: string; onError: (m: string) => void }) {
  const [busy, setBusy] = useState(false);
  async function play() {
    setBusy(true);
    try {
      const blob = await apiBlob(`/api/workspaces/${workspaceId}/voice/speak/`, {
        text: text.slice(0, 1500),
        language: detectLanguage(text),
      });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
    } catch (err) {
      onError(formatErrors(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <button type="button" onClick={play} disabled={busy} className="mt-1 text-xs text-zinc-500 underline">
      {busy ? "Loading…" : "Read aloud"}
    </button>
  );
}
