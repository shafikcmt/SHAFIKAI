/**
 * Chat, models, usage and BYOK key calls. Streaming replies arrive as Server-Sent Events from
 * POST /api/workspaces/{ws}/conversations/{id}/messages/.
 */
import type { ToolStep } from "./agent";
import { ApiError, readCookie, request, type ClientOptions } from "./auth";

export type MessageStatus = "complete" | "streaming" | "error" | "cancelled";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  error: string;
  model_key: string;
  created_at: string;
  tool_log?: ToolStep[];
  /** Name of the skill the assistant used for this reply, if any. */
  skill?: string | null;
}

export interface Conversation {
  id: string;
  title: string;
  model: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export interface AIModelInfo {
  key: string;
  display_name: string;
  vendor: string;
  max_output_tokens: number;
  usable: boolean;
  needs_key: boolean;
}

export interface UsageSummary {
  plan_code: string | null;
  plan_name: string | null;
  daily_limit: number;
  monthly_limit: number;
  used_today: number;
  used_this_month: number;
}

export type Vendor = "mock" | "openai" | "anthropic" | "gemini" | "ollama";

export interface Credential {
  id: string;
  vendor: Vendor;
  label: string;
  last4: string;
  created_at: string;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
}

export type StreamEvent =
  | {
      event: "start";
      data: { user_message: ChatMessage; assistant_message_id: string; model: string; persona?: string; skill?: string | null };
    }
  | { event: "delta"; data: { text: string } }
  | { event: "tool"; data: ToolStep }
  | { event: "done"; data: { message: ChatMessage } }
  | { event: "error"; data: { detail: string; message: ChatMessage } };

/**
 * Split an SSE buffer into complete events. Returns the parsed events and the leftover text
 * that does not yet end in a blank line.
 */
export function parseSse(buffer: string): { events: StreamEvent[]; rest: string } {
  const events: StreamEvent[] = [];
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (!data.length) continue;
    try {
      events.push({ event, data: JSON.parse(data.join("\n")) } as StreamEvent);
    } catch {
      // Ignore malformed blocks rather than breaking the whole stream.
    }
  }
  return { events, rest };
}

export function createChatClient(opts: ClientOptions = {}) {
  const ws = (id: string) => `/api/workspaces/${id}`;
  return {
    listConversations: (wsId: string) => request<Conversation[]>("GET", `${ws(wsId)}/conversations/`, undefined, opts),
    createConversation: (wsId: string, input: { model?: string | null } = {}) =>
      request<Conversation>("POST", `${ws(wsId)}/conversations/`, input, opts),
    getConversation: (wsId: string, id: string) =>
      request<ConversationDetail>("GET", `${ws(wsId)}/conversations/${id}/`, undefined, opts),
    updateConversation: (wsId: string, id: string, input: { title?: string; model?: string | null }) =>
      request<ConversationDetail>("PATCH", `${ws(wsId)}/conversations/${id}/`, input, opts),
    deleteConversation: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/conversations/${id}/`, undefined, opts),
    cancelMessage: (wsId: string, chatId: string, messageId: string) =>
      request<{ status: MessageStatus }>(
        "POST",
        `${ws(wsId)}/conversations/${chatId}/messages/${messageId}/cancel/`,
        undefined,
        opts,
      ),
    models: (wsId: string) =>
      request<{ default: string | null; models: AIModelInfo[] }>("GET", `${ws(wsId)}/ai/models/`, undefined, opts),
    usage: (wsId: string) => request<UsageSummary>("GET", `${ws(wsId)}/usage/`, undefined, opts),
    listCredentials: (wsId: string) => request<Credential[]>("GET", `${ws(wsId)}/ai/credentials/`, undefined, opts),
    saveCredential: (wsId: string, input: { vendor: Vendor; api_key: string; label?: string }) =>
      request<Credential>("POST", `${ws(wsId)}/ai/credentials/`, input, opts),
    deleteCredential: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/ai/credentials/${id}/`, undefined, opts),
    testCredential: (wsId: string, id: string) =>
      request<{ ok: boolean; message: string }>("POST", `${ws(wsId)}/ai/credentials/${id}/test/`, undefined, opts),

    /** Send a message and call `onEvent` for each streamed event. Throws ApiError on 4xx. */
    async streamMessage(
      wsId: string,
      chatId: string,
      content: string,
      onEvent: (e: StreamEvent) => void,
      signal?: AbortSignal,
    ): Promise<void> {
      const fetchImpl = opts.fetchImpl ?? fetch;
      const headers: Record<string, string> = {
        // JSON stays acceptable so 4xx errors (limits, unusable model) come back as JSON.
        Accept: "text/event-stream, application/json;q=0.9",
        "Content-Type": "application/json",
      };
      const token = readCookie("csrftoken", opts.cookieHeader);
      if (token) headers["X-CSRFToken"] = token;
      const res = await fetchImpl(`${opts.baseUrl ?? ""}${ws(wsId)}/conversations/${chatId}/messages/`, {
        method: "POST",
        headers,
        body: JSON.stringify({ content }),
        credentials: "same-origin",
        cache: "no-store",
        signal,
      });
      if (!res.ok || !res.body) {
        const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
        throw new ApiError(res.status, data);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parsed = parseSse(buffer);
        buffer = parsed.rest;
        parsed.events.forEach(onEvent);
      }
      const tail = parseSse(buffer + "\n\n");
      tail.events.forEach(onEvent);
    },
  };
}

export type ChatClient = ReturnType<typeof createChatClient>;
