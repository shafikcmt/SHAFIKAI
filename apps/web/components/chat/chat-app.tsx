"use client";

import {
  ApiError,
  createChatClient,
  type AIModelInfo,
  type ChatMessage,
  type Conversation,
  type StreamEvent,
} from "@shafik/api-client";
import { useCallback, useEffect, useRef, useState } from "react";

import { Markdown } from "@/components/chat/markdown";
import { Button } from "@/components/ui/button";
import { FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface Props {
  locale: Locale;
  workspaceId: string;
  canWrite: boolean;
  initialConversations: Conversation[];
  models: AIModelInfo[];
  defaultModel: string | null;
}

const api = createChatClient();

export function ChatApp({ locale, workspaceId, canWrite, initialConversations, models, defaultModel }: Props) {
  const [conversations, setConversations] = useState(initialConversations);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [model, setModel] = useState<string | null>(defaultModel);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const replyId = useRef<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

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
    if (activeId) await api.updateConversation(workspaceId, activeId, { model: key });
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
        },
      ]);
    } else if (e.event === "delta") {
      const id = replyId.current;
      setMessages((list) => list.map((m) => (m.id === id ? { ...m, content: m.content + e.data.text } : m)));
    } else {
      const final = e.data.message;
      setMessages((list) => list.map((m) => (m.id === final.id ? final : m)));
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
      await api.streamMessage(workspaceId, chatId, content, onEvent, abort.current.signal);
      setConversations((list) => {
        const current = list.find((c) => c.id === chatId);
        if (!current) return list;
        const updated = { ...current, title: current.title || content.slice(0, 60) };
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
      await api.cancelMessage(workspaceId, activeId, replyId.current).catch(() => abort.current?.abort());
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
        <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto md:max-h-none" aria-label={t(locale, "chatTitle")}>
          {conversations.length === 0 && <li className="px-2 py-2 text-sm text-slate-500">{t(locale, "noChats")}</li>}
          {conversations.map((c) => (
            <li key={c.id} className="group flex items-center gap-1">
              <button
                type="button"
                onClick={() => open(c.id)}
                aria-current={c.id === activeId ? "true" : undefined}
                className={cn(
                  "min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-left text-sm",
                  c.id === activeId ? "bg-indigo-50 font-medium text-indigo-900" : "text-slate-700 hover:bg-slate-100",
                )}
              >
                {c.title || t(locale, "untitled")}
              </button>
              <button
                type="button"
                onClick={() => remove(c.id)}
                aria-label={`${t(locale, "deleteChat")}: ${c.title || t(locale, "untitled")}`}
                className="rounded px-2 py-1 text-xs text-slate-500 hover:bg-red-50 hover:text-red-700"
              >
                {t(locale, "deleteKey")}
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="flex min-h-[60vh] min-w-0 flex-1 flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <h1 className="text-lg font-semibold text-slate-900">{t(locale, "chatTitle")}</h1>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            {t(locale, "model")}
            <select
              value={model ?? ""}
              onChange={(e) => changeModel(e.target.value)}
              disabled={streaming}
              className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm"
            >
              {models.map((m) => (
                <option key={m.key} value={m.key} disabled={!m.usable}>
                  {m.display_name}
                  {m.needs_key ? ` (${t(locale, "needsKey")})` : !m.usable ? ` (${t(locale, "unavailable")})` : ""}
                </option>
              ))}
            </select>
          </label>
        </header>

        <div className="flex-1 overflow-y-auto px-4 py-4" aria-live="polite" data-testid="chat-log">
          {messages.length === 0 && <p className="text-sm text-slate-500">{t(locale, "emptyChat")}</p>}
          <ol className="flex flex-col gap-4">
            {messages.map((m) => (
              <li key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-2xl px-4 py-2.5",
                    m.role === "user" ? "bg-indigo-600 text-white" : "bg-slate-50 ring-1 ring-slate-200",
                  )}
                  data-role={m.role}
                  data-status={m.status}
                >
                  <span className="sr-only">{t(locale, m.role === "user" ? "you" : "assistant")}: </span>
                  {m.role === "user" ? (
                    <p className="whitespace-pre-wrap text-[15px]">{m.content}</p>
                  ) : (
                    <>
                      {m.content && <Markdown text={m.content} />}
                      {m.status === "streaming" && (
                        <span className="inline-block h-4 w-2 animate-pulse bg-slate-400 align-middle" aria-hidden />
                      )}
                      {m.status === "cancelled" && (
                        <p className="mt-1 text-xs text-slate-500">{t(locale, "replyCancelled")}</p>
                      )}
                      {m.status === "error" && <p className="mt-1 text-sm text-red-700">{m.error}</p>}
                    </>
                  )}
                </div>
              </li>
            ))}
          </ol>
          <div ref={bottom} />
        </div>

        <form onSubmit={send} className="flex flex-col gap-2 border-t border-slate-200 p-3">
          {error && <FormAlert>{error}</FormAlert>}
          <div className="flex items-end gap-2">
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
              className="min-h-11 flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-base outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200"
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
        </form>
      </section>
    </div>
  );
}
