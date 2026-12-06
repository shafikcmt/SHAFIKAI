import { API_BASE_URL } from "@/lib/api";
import { ApiError, getCsrf } from "@/lib/client";
import { parseSse } from "@/lib/sse";

/** Stream one assistant reply. Abort the signal to cancel; the server settles partial usage. */
export async function streamMessage(opts: {
  workspaceId: string;
  conversationId: string;
  content: string;
  model?: string;
  signal: AbortSignal;
  onDelta: (text: string) => void;
}): Promise<{ completed: boolean }> {
  const res = await fetch(
    `${API_BASE_URL}/api/workspaces/${opts.workspaceId}/conversations/${opts.conversationId}/messages/`,
    {
      method: "POST",
      credentials: "include",
      signal: opts.signal,
      headers: { "Content-Type": "application/json", "X-CSRFToken": await getCsrf(fetch) },
      body: JSON.stringify({ content: opts.content, model: opts.model || undefined }),
    },
  );
  if (!res.ok || !res.body) {
    throw new ApiError(res.status, (await res.json().catch(() => ({}))) as Record<string, unknown>);
  }
  let completed = false;
  for await (const ev of parseSse(res.body)) {
    if (ev.event === "delta") opts.onDelta(String(ev.data.text ?? ""));
    else if (ev.event === "error") throw new ApiError(500, ev.data);
    else if (ev.event === "done") completed = true;
  }
  return { completed };
}
