/** Connected mailboxes and synced mail. Mail is private to the user who connected it. */
import { request, type ClientOptions } from "./auth";

export interface Mailbox {
  id: string;
  provider: "gmail";
  email: string;
  status: "active" | "needs_reconnect";
  last_synced_at: string | null;
  last_error: string;
  created_at: string;
}

export interface MailSummary {
  id: string;
  mailbox: string;
  from_name: string;
  from_email: string;
  subject: string;
  snippet: string;
  received_at: string;
  is_unread: boolean;
}

export interface MailDetail extends MailSummary {
  to: string;
  cc: string;
  body_text: string;
  thread_id: string;
}

export function createMailClient(opts: ClientOptions = {}) {
  const base = (id: string) => `/api/workspaces/${id}/mail`;
  return {
    mailboxes: (wsId: string) =>
      request<{ configured: boolean; mailboxes: Mailbox[] }>("GET", `${base(wsId)}/mailboxes/`, undefined, opts),
    connect: (wsId: string) => request<{ url: string }>("POST", `${base(wsId)}/connect/`, undefined, opts),
    disconnect: (wsId: string, id: string) =>
      request<void>("DELETE", `${base(wsId)}/mailboxes/${id}/`, undefined, opts),
    sync: (wsId: string, id: string) =>
      request<{ status: string }>("POST", `${base(wsId)}/mailboxes/${id}/sync/`, undefined, opts),
    messages: (wsId: string, params: { q?: string; unread?: boolean; mailbox?: string } = {}) => {
      const qs = new URLSearchParams();
      if (params.q) qs.set("q", params.q);
      if (params.unread) qs.set("unread", "1");
      if (params.mailbox) qs.set("mailbox", params.mailbox);
      const suffix = qs.toString() ? `?${qs}` : "";
      return request<MailSummary[]>("GET", `${base(wsId)}/messages/${suffix}`, undefined, opts);
    },
    message: (wsId: string, id: string) => request<MailDetail>("GET", `${base(wsId)}/messages/${id}/`, undefined, opts),
  };
}
