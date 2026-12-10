/** Custom skills, skill templates, sample replies (teach by example) and the knowledge base. */
import type { ToolStep } from "./agent";
import { ApiError, readCookie, request, type ClientOptions } from "./auth";

export interface Skill {
  id: string;
  name: string;
  description: string;
  triggers: string[];
  steps: string;
  allowed_tools: string[];
  enabled: boolean;
  schedule_hour: number | null;
  timezone: string;
  last_run_on: string | null;
  created_at: string;
  updated_at: string;
}

export type SkillInput = Pick<Skill, "name" | "steps"> &
  Partial<Pick<Skill, "description" | "triggers" | "allowed_tools" | "enabled" | "schedule_hour" | "timezone">>;

export interface SkillTemplate {
  id: string;
  name: string;
  description: string;
  triggers: string[];
  steps: string;
  allowed_tools: string[];
}

export interface TestRunResult {
  status: string;
  reply: string;
  log: ToolStep[];
  stop_reason: string;
}

export interface SampleReply {
  id: string;
  situation: string;
  reply: string;
  created_at: string;
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  kind: "pdf" | "docx" | "xlsx" | "txt";
  size_bytes: number;
  chunk_count: number;
  created_at: string;
}

/** Tools a skill may use. Mirrors the server registry; the server validates the list again. */
export const SKILL_TOOLS = [
  { name: "web_search", risk: "read" },
  { name: "search_notes", risk: "read" },
  { name: "search_knowledge", risk: "read" },
  { name: "list_reminders", risk: "read" },
  { name: "list_events", risk: "read" },
  { name: "save_note", risk: "write" },
  { name: "create_reminder", risk: "write" },
  { name: "create_event", risk: "write" },
  { name: "remember", risk: "write" },
] as const;

export function createSkillsClient(opts: ClientOptions = {}) {
  const ws = (id: string) => `/api/workspaces/${id}`;
  return {
    skills: (wsId: string) => request<Skill[]>("GET", `${ws(wsId)}/skills/`, undefined, opts),
    createSkill: (wsId: string, input: SkillInput) =>
      request<Skill>("POST", `${ws(wsId)}/skills/`, input, opts),
    updateSkill: (wsId: string, id: string, input: Partial<SkillInput>) =>
      request<Skill>("PATCH", `${ws(wsId)}/skills/${id}/`, input, opts),
    deleteSkill: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/skills/${id}/`, undefined, opts),
    testRun: (wsId: string, id: string, input: string) =>
      request<TestRunResult>("POST", `${ws(wsId)}/skills/${id}/test-run/`, { input }, opts),
    templates: (wsId: string) =>
      request<SkillTemplate[]>("GET", `${ws(wsId)}/skill-templates/`, undefined, opts),
    copyTemplate: (wsId: string, id: string) =>
      request<Skill>("POST", `${ws(wsId)}/skill-templates/${id}/copy/`, undefined, opts),
    samples: (wsId: string) => request<SampleReply[]>("GET", `${ws(wsId)}/samples/`, undefined, opts),
    addSample: (wsId: string, input: { situation: string; reply: string }) =>
      request<SampleReply>("POST", `${ws(wsId)}/samples/`, input, opts),
    deleteSample: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/samples/${id}/`, undefined, opts),
    documents: (wsId: string) =>
      request<KnowledgeDocument[]>("GET", `${ws(wsId)}/knowledge/`, undefined, opts),
    deleteDocument: (wsId: string, id: string) =>
      request<void>("DELETE", `${ws(wsId)}/knowledge/${id}/`, undefined, opts),
    /** Multipart upload; the browser sets the boundary, so no Content-Type header here. */
    uploadDocument: async (wsId: string, file: File): Promise<KnowledgeDocument> => {
      const form = new FormData();
      form.append("file", file);
      const headers: Record<string, string> = { Accept: "application/json" };
      const token = readCookie("csrftoken", opts.cookieHeader);
      if (token) headers["X-CSRFToken"] = token;
      const res = await (opts.fetchImpl ?? fetch)(`${opts.baseUrl ?? ""}${ws(wsId)}/knowledge/`, {
        method: "POST",
        headers,
        body: form,
        credentials: "same-origin",
        cache: "no-store",
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) throw new ApiError(res.status, data);
      return data as unknown as KnowledgeDocument;
    },
  };
}

export type SkillsClient = ReturnType<typeof createSkillsClient>;
