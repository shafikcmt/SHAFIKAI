/** Personal Agent: persona, approvals, memory, notes, reminders and the daily brief. */
import { request, type ClientOptions } from "./auth";

export type Personality = "friendly" | "professional" | "concise";
export type PersonaLanguage = "auto" | "en" | "bn";
export type PersonaVoice = "default" | "calm" | "bright";

export interface Persona {
  name: string;
  personality: Personality;
  language: PersonaLanguage;
  instructions: string;
  voice: PersonaVoice;
  /** IANA time zone, e.g. "Asia/Dhaka". */
  time_zone: string;
}

export type ApprovalStatus = "pending" | "executed" | "rejected" | "failed";

export interface Approval {
  id: string;
  tool: string;
  risk: string;
  summary: string;
  arguments: Record<string, unknown>;
  status: ApprovalStatus;
  result: string;
  created_at: string;
  decided_at: string | null;
}

export interface MemoryItem {
  id: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface Note {
  id: string;
  title: string;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface Reminder {
  id: string;
  text: string;
  due_at: string;
  status: "scheduled" | "due" | "done" | "cancelled";
  created_at: string;
}

export interface DigestInfo {
  setting: { enabled: boolean; hour: number; timezone: string; last_sent_on: string | null };
  latest: {
    for_date: string;
    content: { reminders: { text: string; due_at: string }[]; pending_approvals: number };
    created_at: string;
  } | null;
}

/** One tool step the agent took, as streamed and as stored on the reply. */
export interface ToolStep {
  tool: string;
  risk?: string;
  summary?: string;
  status: "done" | "needs_approval" | "would_ask_approval" | "error";
  result: string;
  approval_id?: string;
}

export function createAgentClient(opts: ClientOptions = {}) {
  const ws = (id: string) => `/api/workspaces/${id}`;
  return {
    persona: (wsId: string) => request<Persona>("GET", `${ws(wsId)}/persona/`, undefined, opts),
    updatePersona: (wsId: string, input: Partial<Persona>) =>
      request<Persona>("PATCH", `${ws(wsId)}/persona/`, input, opts),
    approvals: (wsId: string, status?: ApprovalStatus) =>
      request<Approval[]>("GET", `${ws(wsId)}/approvals/${status ? `?status=${status}` : ""}`, undefined, opts),
    approve: (wsId: string, id: string) =>
      request<Approval>("POST", `${ws(wsId)}/approvals/${id}/approve/`, undefined, opts),
    reject: (wsId: string, id: string) =>
      request<Approval>("POST", `${ws(wsId)}/approvals/${id}/reject/`, undefined, opts),
    memory: (wsId: string) => request<MemoryItem[]>("GET", `${ws(wsId)}/memory/`, undefined, opts),
    addMemory: (wsId: string, content: string) =>
      request<MemoryItem>("POST", `${ws(wsId)}/memory/`, { content }, opts),
    updateMemory: (wsId: string, id: string, content: string) =>
      request<MemoryItem>("PATCH", `${ws(wsId)}/memory/${id}/`, { content }, opts),
    deleteMemory: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/memory/${id}/`, undefined, opts),
    memoryExportUrl: (wsId: string) => `${ws(wsId)}/memory/export/`,
    notes: (wsId: string) => request<Note[]>("GET", `${ws(wsId)}/notes/`, undefined, opts),
    deleteNote: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/notes/${id}/`, undefined, opts),
    reminders: (wsId: string, openOnly = false) =>
      request<Reminder[]>("GET", `${ws(wsId)}/reminders/${openOnly ? "?open=1" : ""}`, undefined, opts),
    setReminderStatus: (wsId: string, id: string, status: "done" | "cancelled") =>
      request<Reminder>("PATCH", `${ws(wsId)}/reminders/${id}/`, { status }, opts),
    digest: (wsId: string) => request<DigestInfo>("GET", `${ws(wsId)}/digest/`, undefined, opts),
    updateDigest: (wsId: string, input: Partial<DigestInfo["setting"]>) =>
      request<DigestInfo>("PATCH", `${ws(wsId)}/digest/`, input, opts),
  };
}

export type AgentClient = ReturnType<typeof createAgentClient>;
