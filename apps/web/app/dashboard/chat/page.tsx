"use client";

import { useEffect, useRef, useState } from "react";

import { Markdown } from "@/components/markdown";
import { PendingApprovals } from "@/components/pending-approvals";
import { PushToTalk } from "@/components/push-to-talk";
import { ReadAloud } from "@/components/read-aloud";
import { streamMessage } from "@/lib/chat";
import {
  apiFetch,
  formatErrors,
  type AgentRun,
  type Approval,
  type ChatMessage,
  type Conversation,
  type Model,
} from "@/lib/client";

import { useMe } from "../layout";

export default function ChatPage() {
  const me = useMe();
  const ws = me?.workspaces[0]?.id;
  const base = `/api/workspaces/${ws}`;

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [model, setModel] = useState("");
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [agentMode, setAgentMode] = useState(true);
  const [voiceLang, setVoiceLang] = useState<"en" | "bn">("en");
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [approvalVersion, setApprovalVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const [listVersion, setListVersion] = useState(0);
  const refreshList = () => setListVersion((v) => v + 1);

  useEffect(() => {
    if (!ws) return;
    apiFetch<Conversation[]>(`${base}/conversations/`).then(setConversations);
  }, [ws, base, listVersion]);

  useEffect(() => {
    if (!ws) return;
    apiFetch<Approval[]>(`${base}/approvals/?status=pending`).then(setApprovals);
  }, [ws, base, approvalVersion]);

  useEffect(() => {
    if (!ws) return;
    apiFetch<Model[]>(`${base}/models/`).then((m) => {
      setModels(m);
      setModel(m.find((x) => x.default)?.id ?? "");
    });
  }, [ws, base]);

  async function open(id: string) {
    setActiveId(id);
    setError(null);
    const detail = await apiFetch<{ messages: ChatMessage[] }>(`${base}/conversations/${id}/`);
    setMessages(detail.messages);
  }

  async function remove(id: string) {
    await apiFetch(`${base}/conversations/${id}/`, { method: "DELETE" });
    if (id === activeId) {
      setActiveId(null);
      setMessages([]);
    }
    refreshList();
  }

  async function sendAgent(content: string) {
    setError(null);
    setStreaming(true);
    setInput("");
    try {
      const run = await apiFetch<AgentRun>(`${base}/agent/runs/`, {
        method: "POST",
        body: { content, conversation_id: activeId ?? undefined, model: model || undefined },
      });
      setActiveId(run.conversation_id);
      await open(run.conversation_id);
    } catch (err) {
      setError(formatErrors(err));
    } finally {
      setStreaming(false);
      setApprovalVersion((v) => v + 1);
      refreshList();
    }
  }

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || streaming) return;
    if (agentMode) return sendAgent(content);
    setError(null);
    let id = activeId;
    try {
      if (!id) {
        const c = await apiFetch<Conversation>(`${base}/conversations/`, { method: "POST", body: {} });
        id = c.id;
        setActiveId(id);
      }
      setInput("");
      const draftId = `draft-${Date.now()}`;
      setMessages((m) => [
        ...m,
        { id: `u-${draftId}`, role: "user", content, status: "complete" },
        { id: draftId, role: "assistant", content: "", status: "streaming" },
      ]);
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setStreaming(true);
      await streamMessage({
        workspaceId: ws!,
        conversationId: id,
        content,
        model,
        signal: ctrl.signal,
        onDelta: (t) =>
          setMessages((m) => m.map((x) => (x.id === draftId ? { ...x, content: x.content + t } : x))),
      });
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(formatErrors(err));
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
      if (id) await open(id);
      refreshList();
    }
  }

  return (
    <div className="flex h-[calc(100vh-3rem)] gap-4">
      <aside className="flex w-56 flex-col gap-2 overflow-y-auto border-r border-zinc-200 pr-3">
        <button
          onClick={() => {
            setActiveId(null);
            setMessages([]);
            setError(null);
          }}
          className="rounded border border-zinc-300 px-2 py-1 text-sm"
        >
          New chat
        </button>
        {conversations.map((c) => (
          <div key={c.id} className="flex items-center gap-1 text-sm">
            <button
              onClick={() => open(c.id)}
              className={`flex-1 truncate rounded px-2 py-1 text-left hover:bg-zinc-100 ${c.id === activeId ? "bg-zinc-100 font-medium" : ""}`}
            >
              {c.title}
            </button>
            <button aria-label={`Delete ${c.title}`} onClick={() => remove(c.id)} className="text-zinc-500">
              ×
            </button>
          </div>
        ))}
      </aside>

      <div className="flex flex-1 flex-col gap-3">
        <div className="flex-1 space-y-3 overflow-y-auto" data-testid="messages">
          {messages.length === 0 && <p className="text-sm text-zinc-500">Say hello to get started.</p>}
          {messages.map((m) => (
            <div
              key={m.id}
              className={m.role === "user" ? "ml-auto max-w-[80%] rounded bg-zinc-900 p-3 text-white" : "max-w-[80%] rounded bg-zinc-50 p-3"}
            >
              {m.role === "assistant" ? <Markdown>{m.content || "…"}</Markdown> : <p className="whitespace-pre-wrap">{m.content}</p>}
              {m.status === "cancelled" && <p className="mt-1 text-xs text-zinc-500">Stopped</p>}
              {m.role === "assistant" && m.content && ws && !m.id.startsWith("draft-") && (
                <ReadAloud workspaceId={ws} text={m.content} onError={setError} />
              )}
            </div>
          ))}
        </div>
        {ws && (
          <PendingApprovals
            workspaceId={ws}
            approvals={approvals}
            onDecided={() => {
              setApprovalVersion((v) => v + 1);
              if (activeId) open(activeId);
            }}
          />
        )}
        {error && (
          <p role="alert" className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">
            {error}
          </p>
        )}
        <form onSubmit={send} className="flex gap-2">
          <select
            aria-label="Model"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            className="rounded border border-zinc-300 px-2 text-sm"
          >
            {models.map((m) => (
              <option key={m.id} value={m.id} disabled={!m.available}>
                {m.label}
                {m.key_source === "byok" ? " (your key)" : ""}
                {!m.available ? " — unavailable" : ""}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1 text-sm">
            <input type="checkbox" checked={agentMode} onChange={(e) => setAgentMode(e.target.checked)} />
            Agent
          </label>
          {ws && (
            <>
              <select aria-label="Voice language" value={voiceLang} onChange={(e) => setVoiceLang(e.target.value as "en" | "bn")} className="rounded border border-zinc-300 px-2 text-sm">
                <option value="en">EN</option>
                <option value="bn">বাং</option>
              </select>
              <PushToTalk workspaceId={ws} language={voiceLang} onTranscript={(t) => setInput((v) => (v ? `${v} ${t}` : t))} onError={setError} />
            </>
          )}
          <input
            aria-label="Message"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            className="flex-1 rounded border border-zinc-300 px-3 py-2"
            placeholder="Type a message"
          />
          {streaming ? (
            <button type="button" onClick={() => abortRef.current?.abort()} className="rounded border border-zinc-400 px-3 py-2">
              Stop
            </button>
          ) : (
            <button type="submit" className="rounded bg-zinc-900 px-3 py-2 text-white">
              Send
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
