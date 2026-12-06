import { API_BASE_URL } from "@/lib/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: Record<string, unknown>,
  ) {
    super(typeof body.detail === "string" ? body.detail : `Request failed (${status})`);
  }
}

let csrfToken: string | null = null;

export async function getCsrf(fetcher: typeof fetch): Promise<string> {
  if (!csrfToken) {
    const res = await fetcher(`${API_BASE_URL}/api/auth/csrf/`, { credentials: "include" });
    csrfToken = ((await res.json()) as { csrfToken: string }).csrfToken;
  }
  return csrfToken;
}

/** Browser-side API call: session cookie + CSRF header. Never talks to an AI provider. */
export async function apiFetch<T>(
  path: string,
  init: { method?: string; body?: unknown } = {},
  fetcher: typeof fetch = fetch,
): Promise<T> {
  const method = init.method ?? "GET";
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (method !== "GET") headers["X-CSRFToken"] = await getCsrf(fetcher);
  const res = await fetcher(`${API_BASE_URL}${path}`, {
    method,
    headers,
    credentials: "include",
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  });
  if (res.status === 204) return undefined as T;
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export function resetCsrfCache() {
  csrfToken = null;
}

export function formatErrors(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong. Try again.";
  if (err.body.code === "limit_exceeded") return err.message; // plan limit: show the server's message
  if (err.status === 429) return "Too many attempts. Please wait a minute and try again.";
  const fields = Object.entries(err.body)
    .filter(([k]) => k !== "detail")
    .flatMap(([, v]) => (Array.isArray(v) ? v.map(String) : []));
  return fields.length ? fields.join(" ") : err.message;
}

export type Model = {
  id: string;
  label: string;
  provider: string;
  key_source: "platform" | "byok" | null;
  available: boolean;
  default: boolean;
};
export type Conversation = { id: string; title: string; updated_at: string };
export type ChatMessage = { id: string; role: "user" | "assistant"; content: string; status: string };
export type Usage = {
  plan: string;
  daily_tokens: { used: number; limit: number };
  monthly_tokens: { used: number; limit: number };
  daily_messages: { used: number; limit: number };
};
export type Credential = { provider: string; last4: string };

export type Persona = { name: string; personality: string; language: "en" | "bn"; digest_enabled: boolean };
export type MemoryItem = { id: string; content: string; status: "proposed" | "saved"; source: string };
export type Approval = {
  id: string;
  tool: string;
  risk: string;
  args: Record<string, unknown>;
  status: "pending" | "approved" | "executed" | "rejected" | "failed";
};
export type AgentRun = { id: string; conversation_id: string; status: string; reply: string; approvals: Approval[] };
export type Digest = { id: string; content: string; created_at: string };

export type Plan = {
  code: string;
  name: string;
  prices: { BDT: number; USD: number };
  entitlements: { daily_tokens: number; monthly_tokens: number; daily_messages: number; monthly_credits: number };
};
export type Billing = {
  billing_mode: string;
  effective_plan: string;
  subscription: {
    plan: string;
    status: "trial" | "active" | "past_due" | "canceled";
    trial_ends_at: string | null;
    current_period_end: string | null;
    grace_ends_at: string | null;
    cancel_at_period_end: boolean;
  } | null;
  credit_balance: number;
  payments: { amount_minor: number; currency: string; status: string; plan: string; created_at: string }[];
};

export type TelegramStatus = {
  enabled: boolean;
  mode: string;
  bot_username: string;
  links: { id: string; username: string; created_at: string }[];
};
export type LinkCode = { code: string; expires_in: number; deep_link: string };

export type Me = { id: string; email: string; first_name: string; workspaces: { id: string; name: string }[] };

/** Multipart upload (browser sets the boundary). Same session cookie + CSRF as apiFetch. */
export async function apiForm<T>(path: string, form: FormData, fetcher: typeof fetch = fetch): Promise<T> {
  const res = await fetcher(`${API_BASE_URL}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRFToken": await getCsrf(fetcher) },
    body: form,
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

/** POST JSON and return the raw response body (for audio from /voice/speak/). */
export async function apiBlob(path: string, body: unknown, fetcher: typeof fetch = fetch): Promise<Blob> {
  const res = await fetcher(`${API_BASE_URL}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRFToken": await getCsrf(fetcher) },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))) as Record<string, unknown>);
  return res.blob();
}

export type VoiceUsage = { plan: string; used_seconds: number; limit_seconds: number };

export type DeviceInfo = {
  id: string;
  name: string;
  platform: string;
  created_at: string;
  last_seen_at: string | null;
  revoked_at: string | null;
  online: boolean;
};
export type DeviceList = { limit: number; active: number; devices: DeviceInfo[] };

/** Only same-origin relative paths are allowed as a post-login destination (no open redirect). */
export function safeNext(value: string | null | undefined, fallback = "/dashboard"): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return fallback;
  if (/[\u0000-\u001f]/.test(value)) return fallback;
  return value;
}
