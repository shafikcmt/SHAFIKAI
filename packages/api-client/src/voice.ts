/** Push-to-talk speech-to-text. Audio is sent once, transcribed, and not kept. */
import { ApiError, readCookie, request, type ClientOptions } from "./auth";

export interface VoiceStatus {
  available: boolean;
  backend: string;
  max_seconds: number;
  used_seconds: number;
  limit_minutes: number;
}

export type VoiceLanguage = "" | "en" | "bn";

export function createVoiceClient(opts: ClientOptions = {}) {
  const base = (id: string) => `/api/workspaces/${id}/voice`;
  return {
    status: (wsId: string) => request<VoiceStatus>("GET", `${base(wsId)}/`, undefined, opts),
    transcribe: async (
      wsId: string,
      audio: Blob,
      durationMs: number,
      language: VoiceLanguage = "",
    ): Promise<{ text: string; seconds: number }> => {
      const form = new FormData();
      form.append("audio", audio, "voice");
      form.append("duration_ms", String(Math.round(durationMs)));
      form.append("language", language);
      const headers: Record<string, string> = { Accept: "application/json" };
      const token = readCookie("csrftoken", opts.cookieHeader);
      if (token) headers["X-CSRFToken"] = token;
      const res = await (opts.fetchImpl ?? fetch)(`${opts.baseUrl ?? ""}${base(wsId)}/transcribe/`, {
        method: "POST",
        headers,
        body: form,
        credentials: "same-origin",
        cache: "no-store",
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) throw new ApiError(res.status, data);
      return data as unknown as { text: string; seconds: number };
    },
  };
}
