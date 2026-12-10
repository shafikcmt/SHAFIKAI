"use client";

import {
  ApiError,
  createChatClient,
  type AIModelInfo,
  type ChatMessage,
  type Conversation,
  type PersonaVoice,
  type StreamEvent,
} from "@shafik/api-client";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import { ToolSteps } from "@/components/agent/tool-steps";
import { Markdown } from "@/components/chat/markdown";
import { speak, VoiceInput } from "@/components/chat/voice-input";
import { Button } from "@/components/ui/button";
import { controlClass, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface Props {
  locale: Locale;
  workspaceId: string;
  canWrite: boolean;
  initialConversations: Conversation[];
  models: AIModelInfo[];
  defaultModel: string | null;
  /** The assistant's name and reading voice, from the assistant page. */
  assistant: { name: string; voice: PersonaVoice };
}

const api = createChatClient();

function subscribeReadAloud(onChange: () => void) {
  window.addEventListener("read-aloud", onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener("read-aloud", onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function ChatApp({
  locale,
  workspaceId,
  canWrite,
  initialConversations,
  models,
  defaultModel,
  assistant,
}: Props) {
  const [conversations, setConversations] = useState(initialConversations);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [model, setModel] = useState<string | null>(defaultModel);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Remembered per browser; off by default (and on the server).
  const readAloud = useSyncExternalStore(
    subscribeReadAloud,
    () => localStorage.getItem("readAloud") === "1",
    () => false,
  );
  const replyId = useRef<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  function toggleReadAloud(on: boolean) {
    window.localStorage.setItem("readAloud", on ? "1" : "0");
    window.dispatchEvent(new Event("read-aloud"));
    if (!on && "speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages]);

  const open = useCallback(
    async (id: string) => {
      setError(null);
      const detail = await api.getConversation(workspaceId, id);
      setActiveId(id);
      setMessages(detail.messages);
      setModel(detail.model ?? defaultModel);
    },
    [workspaceId, defaultModel],
  );

  function newChat() {
    setActiveId(null);
    setMessages([]);
    setModel(defaultModel);
    setError(null);
  }

  async function remove(id: string) {
    await api.deleteConversation(workspaceId, id);
    setConversations((list) => list.filter((c) => c.id !== id));
    if (id === activeId) newChat();
  }

  async function changeModel(key: string) {
    setModel(key);
    if (activeId)
      await api.updateConversation(workspaceId, activeId, { model: key });
  }

  function onEvent(e: StreamEvent) {
    if (e.event === "start") {
      replyId.current = e.data.assistant_message_id;
      setMessages((list) => [
        ...list.filter((m) => m.id !== "pending-user"),
        e.data.user_message,
        {
          id: e.data.assistant_message_id,
          role: "assistant",
          content: "",
          status: "streaming",
          error: "",
          model_key: e.data.model,
          created_at: new Date().toISOString(),
          skill: e.data.skill ?? null,
        },
      ]);
    } else if (e.event === "delta") {
      const id = replyId.current;
      setMessages((list) =>
        list.map((m) =>
          m.id === id ? { ...m, content: m.content + e.data.text } : m,
        ),
      );
    } else if (e.event === "tool") {
      const id = replyId.current;
      const step = e.data;
      setMessages((list) =>
        list.map((m) =>
          m.id === id ? { ...m, tool_log: [...(m.tool_log ?? []), step] } : m,
        ),
      );
    } else {
      const final = e.data.message;
      setMessages((list) => list.map((m) => (m.id === final.id ? final : m)));
      if (
        localStorage.getItem("readAloud") === "1" &&
        final.status === "complete" &&
        final.content
      )
        speak(final.content, assistant.voice);
    }
  }

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || streaming) return;
    setError(null);
    setStreaming(true);
    setInput("");
    replyId.current = null;
    let chatId = activeId;
    try {
      if (!chatId) {
        const created = await api.createConversation(workspaceId, { model });
        chatId = created.id;
        setActiveId(created.id);
        setConversations((list) => [created, ...list]);
      }
      setMessages((list) => [
        ...list,
        {
          id: "pending-user",
          role: "user",
          content,
          status: "complete",
          error: "",
          model_key: "",
          created_at: new Date().toISOString(),
        },
      ]);
      abort.current = new AbortController();
      await api.streamMessage(
        workspaceId,
        chatId,
        content,
        onEvent,
        abort.current.signal,
      );
      setConversations((list) => {
        const current = list.find((c) => c.id === chatId);
        if (!current) return list;
        const updated = {
          ...current,
          title: current.title || content.slice(0, 60),
        };
        return [updated, ...list.filter((c) => c.id !== chatId)];
      });
    } catch (err) {
      setMessages((list) => list.filter((m) => m.id !== "pending-user"));
      if (err instanceof ApiError) {
        setError(err.message);
        setInput(content);
      } else if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(t(locale, "genericError"));
      }
    } finally {
      setStreaming(false);
      abort.current = null;
    }
  }

  async function stop() {
    if (activeId && replyId.current) {
      await api
        .cancelMessage(workspaceId, activeId, replyId.current)
        .catch(() => abort.current?.abort());
    } else {
      abort.current?.abort();
    }
  }

  return (
    <div className="flex flex-col gap-4 md:h-[calc(100vh-8rem)] md:flex-row">
      <aside className="flex flex-col gap-2 md:w-60 md:shrink-0">
        <Button variant="outline" onClick={newChat} disabled={!canWrite}>
          + {t(locale, "newChat")}
        </Button>
        <ul
          className="flex max-h-48 flex-col gap-1 overflow-y-auto md:max-h-none"
          aria-label={t(locale, "chatTitle")}
        >
          {conversations.length === 0 && (
            <li className="px-2 py-2 text-sm text-muted">
              {t(locale, "noChats")}
            </li>
          )}
          {conversations.map((c) => (
            <li key={c.id} className="group flex items-center gap-1">
              <button
                type="button"
                onClick={() => open(c.id)}
                aria-current={c.id === activeId ? "true" : undefined}
                className={cn(
                  "min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-left text-sm",
                  c.id === activeId
                    ? "bg-raised font-medium text-fg-strong"
                    : "text-fg-2 hover:bg-surface-2",
                )}
              >
                {c.title || t(locale, "untitled")}
              </button>
              <button
                type="button"
                onClick={() => remove(c.id)}
                aria-label={`${t(locale, "deleteChat")}: ${c.title || t(locale, "untitled")}`}
                className="rounded px-2 py-1 text-xs text-muted hover:bg-danger-bg hover:text-danger"
              >
                {t(locale, "deleteKey")}
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="flex min-h-[60vh] min-w-0 flex-1 flex-col rounded-[14px] border border-line bg-surface">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h1 className="text-lg font-semibold text-fg-strong">
            {t(locale, "chatTitle")}
          </h1>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2 text-sm text-fg-2">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--color-accent)]"
                checked={readAloud}
                onChange={(e) => toggleReadAloud(e.target.checked)}
              />
              {t(locale, "readAloud")}
            </label>
            <label className="flex items-center gap-2 text-sm text-muted">
              {t(locale, "model")}
              <select
                value={model ?? ""}
                onChange={(e) => changeModel(e.target.value)}
                disabled={streaming}
                className={cn(controlClass, "h-9 px-2 text-sm")}
              >
                {models.map((m) => (
                  <option key={m.key} value={m.key} disabled={!m.usable}>
                    {m.display_name}
                    {m.needs_key
                      ? ` (${t(locale, "needsKey")})`
                      : !m.usable
                        ? ` (${t(locale, "unavailable")})`
                        : ""}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </header>

        <div
          className="flex-1 overflow-y-auto px-4 py-4"
          aria-live="polite"
          data-testid="chat-log"
        >
          {messages.length === 0 && (
            <div className="mx-auto flex max-w-md flex-col items-center gap-3 py-8 text-center">
              <div
                aria-hidden
                className="flex h-14 w-14 items-center justify-center rounded-full border border-accent/60 bg-raised font-display text-xl font-bold text-accent"
              >
                {assistant.name.charAt(0).toUpperCase()}
              </div>
              <h2
                className="font-display text-lg font-semibold text-fg-strong"
                data-testid="chat-hello"
              >
                {t(locale, "chatHello").replace("{name}", assistant.name)}
              </h2>
              {canWrite ? (
                <>
                  <p className="text-sm text-muted">{t(locale, "chatHelloSub")}</p>
                  <ul className="flex w-full flex-col gap-2">
                    {(["starter1", "starter2", "starter3"] as const).map((key) => (
                      <li key={key}>
                        <button
                          type="button"
                          onClick={() => setInput(t(locale, key))}
                          className="w-full rounded-lg border border-line bg-surface-2 px-4 py-2.5 text-left text-sm text-fg hover:border-accent/60 hover:text-fg-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                        >
                          {t(locale, key)}
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <p className="text-sm text-muted">{t(locale, "emptyChat")}</p>
              )}
            </div>
          )}
          <ol className="flex flex-col gap-4">
            {messages.map((m) => (
              <li
                key={m.id}
                className={cn(
                  "flex",
                  m.role === "user" ? "justify-end" : "justify-start",
                )}
              >
                <div
                  className={cn(
                    "max-w-[85%] rounded-2xl px-4 py-2.5",
                    m.role === "user"
                      ? "bg-raised text-fg-strong ring-1 ring-accent/30"
                      : "bg-surface-2 ring-1 ring-line",
                  )}
                  data-role={m.role}
                  data-status={m.status}
                >
                  <span className="sr-only">
                    {t(locale, m.role === "user" ? "you" : "assistant")}:{" "}
                  </span>
                  {m.role === "user" ? (
                    <p className="whitespace-pre-wrap text-[15px]">
                      {m.content}
                    </p>
                  ) : (
                    <>
                      {m.skill && (
                        <p className="mb-2 text-xs text-accent-soft">
                          {t(locale, "usingSkill")}: {m.skill}
                        </p>
                      )}
                      <ToolSteps
                        locale={locale}
                        workspaceId={workspaceId}
                        steps={m.tool_log ?? []}
                      />
                      {m.content && <Markdown text={m.content} />}
                      {m.status === "streaming" && (
                        <span
                          className="inline-block h-4 w-2 animate-pulse bg-muted align-middle"
                          aria-hidden
                        />
                      )}
                      {m.status === "cancelled" && (
                        <p className="mt-1 text-xs text-muted">
                          {t(locale, "replyCancelled")}
                        </p>
                      )}
                      {m.status === "error" && (
                        <p className="mt-1 text-sm text-danger">{m.error}</p>
                      )}
                    </>
                  )}
                </div>
              </li>
            ))}
          </ol>
          <div ref={bottom} />
        </div>

        <form
          onSubmit={send}
          className="flex flex-col gap-2 border-t border-line p-3"
        >
          {error && <FormAlert>{error}</FormAlert>}
          <div className="flex flex-wrap items-end gap-2 sm:flex-nowrap">
            <label htmlFor="chat-input" className="sr-only">
              {t(locale, "chatPlaceholder")}
            </label>
            <textarea
              id="chat-input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              rows={2}
              maxLength={8000}
              disabled={!canWrite}
              placeholder={t(locale, "chatPlaceholder")}
              className={cn(
                controlClass,
                "min-h-11 min-w-0 flex-1 basis-full resize-none px-3 py-2 text-base sm:basis-0",
              )}
            />
            <div className="ml-auto flex shrink-0 gap-2">
              <VoiceInput
                locale={locale}
                workspaceId={workspaceId}
                disabled={!canWrite || streaming}
                onText={(text) =>
                  setInput((current) => (current ? `${current} ${text}` : text))
                }
                onError={setError}
              />
              {streaming ? (
                <Button type="button" variant="outline" onClick={stop}>
                  {t(locale, "stop")}
                </Button>
              ) : (
                <Button type="submit" disabled={!canWrite || !input.trim()}>
                  {t(locale, "send")}
                </Button>
              )}
            </div>
          </div>
        </form>
      </section>
    </div>
  );
}
