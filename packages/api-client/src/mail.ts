/** Connected mailboxes and synced mail. Mail is private to the user who connected it. */
import { request, type ClientOptions } from "./auth";

export type MailProvider = "gmail" | "outlook" | "imap";

export interface Mailbox {
  id: string;
  provider: MailProvider;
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
  /** Why the mail looks important ("" when it does not). Shown next to the mail. */
  important_reason: string;
}

export interface MailDetail extends MailSummary {
  to: string;
  cc: string;
  body_text: string;
  thread_id: string;
  /** The user's unsent reply draft for this mail, if any. */
  draft: MailDraft | null;
}

export interface MailDraft {
  id: string;
  mailbox: string;
  mailbox_email: string;
  reply_to: string | null;
  to: string;
  cc: string;
  subject: string;
  body: string;
  status: "draft" | "sending" | "sent";
  ai_written: boolean;
  sent_at: string | null;
  last_error: string;
  created_at: string;
}

/** Mail AI allowance this month, and whether the plan's model may read mail at all. */
export interface ImapSettings {
  imap_host: string;
  imap_port: number;
  smtp_host: string;
  smtp_port: number;
}

export interface ImapInput {
  email: string;
  password: string;
  username?: string;
  imap_host?: string;
  smtp_host?: string;
  smtp_port?: number;
}

export interface MailAiStatus {
  private_model_ok: boolean;
  summaries_used: number;
  summaries_limit: number;
  drafts_used: number;
  drafts_limit: number;
}

export interface InboxSummary {
  summary: string;
  count: number;
  unread_only: boolean;
}

export type MailLanguage = "en" | "bn";

export interface SendInput {
  to: string;
  cc: string;
  subject: string;
  body: string;
}

export function createMailClient(opts: ClientOptions = {}) {
  const base = (id: string) => `/api/workspaces/${id}/mail`;
  return {
    mailboxes: (wsId: string) =>
      request<{
        configured: boolean;
        providers: Record<MailProvider, boolean>;
        mailboxes: Mailbox[];
        ai: MailAiStatus;
      }>("GET", `${base(wsId)}/mailboxes/`, undefined, opts),
    connect: (wsId: string, provider: MailProvider = "gmail") =>
      request<{ url: string }>("POST", `${base(wsId)}/connect/`, { provider }, opts),
    connectImap: (wsId: string, input: ImapInput) =>
      request<Mailbox>("POST", `${base(wsId)}/imap/`, input, opts),
    guessImap: (wsId: string, email: string) =>
      request<{ settings: ImapSettings | null }>(
        "GET",
        `${base(wsId)}/imap/guess/?${new URLSearchParams({ email })}`,
        undefined,
        opts,
      ),
    disconnect: (wsId: string, id: string) =>
      request<void>("DELETE", `${base(wsId)}/mailboxes/${id}/`, undefined, opts),
    sync: (wsId: string, id: string) =>
      request<{ status: string }>("POST", `${base(wsId)}/mailboxes/${id}/sync/`, undefined, opts),
    messages: (
      wsId: string,
      params: { q?: string; unread?: boolean; important?: boolean; mailbox?: string } = {},
    ) => {
      const qs = new URLSearchParams();
      if (params.q) qs.set("q", params.q);
      if (params.unread) qs.set("unread", "1");
      if (params.important) qs.set("important", "1");
      if (params.mailbox) qs.set("mailbox", params.mailbox);
      const suffix = qs.toString() ? `?${qs}` : "";
      return request<MailSummary[]>("GET", `${base(wsId)}/messages/${suffix}`, undefined, opts);
    },
    message: (wsId: string, id: string) => request<MailDetail>("GET", `${base(wsId)}/messages/${id}/`, undefined, opts),
    summarize: (wsId: string, language: MailLanguage, mailbox?: string) =>
      request<InboxSummary>("POST", `${base(wsId)}/summary/`, { language, ...(mailbox ? { mailbox } : {}) }, opts),
    draftReply: (wsId: string, messageId: string, input: { instructions?: string; language?: MailLanguage | "" } = {}) =>
      request<MailDraft>("POST", `${base(wsId)}/messages/${messageId}/draft/`, input, opts),
    sendDraft: (wsId: string, draftId: string, input: SendInput) =>
      request<MailDraft>("POST", `${base(wsId)}/drafts/${draftId}/send/`, input, opts),
    discardDraft: (wsId: string, draftId: string) =>
      request<void>("DELETE", `${base(wsId)}/drafts/${draftId}/`, undefined, opts),
  };
}
