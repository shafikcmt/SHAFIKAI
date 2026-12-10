/**
 * Auth + workspace calls. In the browser they go to same-origin `/api/...` (Next.js proxies to
 * Django), so the session cookie stays HttpOnly and first-party. Unsafe methods send the CSRF
 * token from the `csrftoken` cookie, which Django sets on GET /api/auth/csrf/.
 */

export type Language = "en" | "bn";
export type Role = "owner" | "admin" | "member" | "viewer";

export interface User {
  id: string;
  email: string;
  name: string;
  language: Language;
  /** Platform staff (admin area). */
  is_staff?: boolean;
}

export interface Workspace {
  id: string;
  name: string;
  is_personal: boolean;
  role: Role | null;
  created_at: string;
}

export interface Me {
  user: User;
  workspaces: Workspace[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: Record<string, unknown>,
  ) {
    super(firstMessage(body) ?? `HTTP ${status}`);
  }

  /** Field-level messages, e.g. { email: "An account with this email already exists." } */
  get fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const [key, value] of Object.entries(this.body)) {
      if (key === "detail") continue;
      const msg = Array.isArray(value) ? value[0] : value;
      if (typeof msg === "string") out[key] = msg;
    }
    return out;
  }
}

function firstMessage(body: Record<string, unknown>): string | undefined {
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    if (typeof value === "string") return value;
  }
  return undefined;
}

export function readCookie(name: string, cookieString?: string): string | undefined {
  const source = cookieString ?? (typeof document !== "undefined" ? document.cookie : "");
  for (const part of source.split(";")) {
    const [k, ...rest] = part.trim().split("=");
    if (k === name) return decodeURIComponent(rest.join("="));
  }
  return undefined;
}

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export interface ClientOptions {
  baseUrl?: string;
  fetchImpl?: FetchLike;
  /** Server-side only: forward the incoming request's Cookie header. */
  cookieHeader?: string;
}

export async function request<T>(method: string, path: string, body: unknown, opts: ClientOptions): Promise<T> {
  const fetchImpl = opts.fetchImpl ?? fetch;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.cookieHeader) headers.Cookie = opts.cookieHeader;
  if (method !== "GET") {
    const token = readCookie("csrftoken", opts.cookieHeader);
    if (token) headers["X-CSRFToken"] = token;
  }
  const res = await fetchImpl(`${opts.baseUrl ?? ""}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  if (res.status === 204) return undefined as T;
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export function createClient(opts: ClientOptions = {}) {
  return {
    ensureCsrf: () => request<{ detail: string }>("GET", "/api/auth/csrf/", undefined, opts),
    signup: (input: { name: string; email: string; password: string }) =>
      request<Me>("POST", "/api/auth/signup/", input, opts),
    login: (input: { email: string; password: string }) => request<Me>("POST", "/api/auth/login/", input, opts),
    logout: () => request<void>("POST", "/api/auth/logout/", undefined, opts),
    me: () => request<Me>("GET", "/api/auth/me/", undefined, opts),
    updateMe: (input: Partial<Pick<User, "name" | "language">>) =>
      request<Me>("PATCH", "/api/auth/me/", input, opts),
    requestPasswordReset: (email: string) =>
      request<{ detail: string }>("POST", "/api/auth/password-reset/", { email }, opts),
    confirmPasswordReset: (input: { uid: string; token: string; new_password: string }) =>
      request<{ detail: string }>("POST", "/api/auth/password-reset/confirm/", input, opts),
    renameWorkspace: (id: string, name: string) =>
      request<Workspace>("PATCH", `/api/workspaces/${id}/`, { name }, opts),
  };
}

export type ApiClient = ReturnType<typeof createClient>;
