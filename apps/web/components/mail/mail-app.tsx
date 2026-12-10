"use client";

import {
  ApiError,
  createMailClient,
  type MailAiStatus,
  type MailDetail,
  type Mailbox,
  type MailProvider,
  type MailSummary,
} from "@shafik/api-client";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

import { ImapForm } from "./imap-form";
import { InboxSummary } from "./inbox-summary";
import { ReplyComposer } from "./reply-composer";

const api = createMailClient();

function when(iso: string, locale: Locale): string {
  const d = new Date(iso);
  const sameDay = d.toDateString() === new Date().toDateString();
  return d.toLocaleString(locale === "bn" ? "bn-BD" : "en-GB", sameDay ? { timeStyle: "short" } : { dateStyle: "medium" });
}

export function MailApp({
  locale,
  workspaceId,
  canConnect,
  providers,
  initialMailboxes,
  initialMessages,
  initialAi,
  outcome,
  reason,
}: {
  locale: Locale;
  workspaceId: string;
  canConnect: boolean;
  providers: Record<MailProvider, boolean>;
  initialMailboxes: Mailbox[];
  initialMessages: MailSummary[];
  initialAi: MailAiStatus;
  outcome: "connected" | "denied" | "error" | null;
  reason: string;
}) {
  const [mailboxes, setMailboxes] = useState(initialMailboxes);
  const anyProvider = providers.gmail || providers.outlook || providers.imap;
  const [imapOpen, setImapOpen] = useState(false);
  const [messages, setMessages] = useState(initialMessages);
  const [open, setOpen] = useState<MailDetail | null>(null);
  const [query, setQuery] = useState("");
  const [unread, setUnread] = useState(false);
  const [important, setImportant] = useState(false);
  const [ai, setAi] = useState(initialAi);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    } finally {
      setBusy(false);
    }
  }

  const reload = (q = query, onlyUnread = unread, onlyImportant = important) =>
    guard(async () => setMessages(await api.messages(workspaceId, { q, unread: onlyUnread, important: onlyImportant })));

  return (
    <div className="flex flex-col gap-6">
      {outcome && (
        <FormAlert tone={outcome === "connected" ? "success" : "error"}>
          {t(locale, `mail_${outcome}`)}
          {reason ? ` ${reason}` : ""}
        </FormAlert>
      )}
      {error && <FormAlert>{error}</FormAlert>}
      {notice && <FormAlert tone="success">{notice}</FormAlert>}

      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="max-w-xl">
            <CardTitle>{t(locale, "mailboxesTitle")}</CardTitle>
            <p className="mt-1 text-sm text-muted">{t(locale, "mailIntro")}</p>
          </div>
          {canConnect && anyProvider && (
            <div className="flex flex-wrap gap-2">
              {(["gmail", "outlook"] as const)
                .filter((p) => providers[p])
                .map((p) => (
                  <Button
                    key={p}
                    variant={p === "gmail" ? "primary" : "outline"}
                    disabled={busy}
                    onClick={() =>
                      guard(async () => {
                        const { url } = await api.connect(workspaceId, p);
                        window.location.assign(url);
                      })
                    }
                  >
                    {t(locale, p === "gmail" ? "connectGmail" : "connectOutlook")}
                  </Button>
                ))}
              {providers.imap && (
                <Button variant="outline" disabled={busy} aria-expanded={imapOpen} onClick={() => setImapOpen((o) => !o)}>
                  {t(locale, "connectOther")}
                </Button>
              )}
            </div>
          )}
        </div>
        {imapOpen && (
          <ImapForm
            locale={locale}
            workspaceId={workspaceId}
            onCancel={() => setImapOpen(false)}
            onConnected={(box) => {
              setMailboxes((list) => [box, ...list.filter((x) => x.id !== box.id)]);
              setImapOpen(false);
              setNotice(t(locale, "mail_connected"));
            }}
          />
        )}
        {!anyProvider && <p className="text-sm text-muted">{t(locale, "mailNotConfigured")}</p>}
        {providers.gmail && <p className="text-xs text-muted">{t(locale, "googleTesting")}</p>}
        {mailboxes.length === 0 ? (
          <p className="text-sm text-muted">{t(locale, "mailNoMailboxes")}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-line rounded-lg border border-line" aria-label={t(locale, "mailboxesTitle")}>
            {mailboxes.map((box) => (
              <li key={box.id} className="flex flex-col gap-3 px-3 py-3 text-sm sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-medium text-fg-strong">{box.email}</span>
                    <Badge>{{ gmail: "Gmail", outlook: "Outlook", imap: "IMAP" }[box.provider]}</Badge>
                    <Badge tone={box.status === "active" ? "ok" : "error"}>
                      {t(locale, box.status === "active" ? "connected" : "needsReconnect")}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-xs text-muted">
                    {box.last_synced_at
                      ? `${t(locale, "lastSynced")}: ${when(box.last_synced_at, locale)}`
                      : t(locale, "neverSynced")}
                    {box.last_error ? ` · ${box.last_error}` : ""}
                  </p>
                </div>
                <div className="flex gap-1">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy || box.status !== "active"}
                    onClick={() =>
                      guard(async () => {
                        await api.sync(workspaceId, box.id);
                        setNotice(t(locale, "syncQueued"));
                      })
                    }
                  >
                    {t(locale, "syncNow")}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    title={t(locale, "disconnectHint")}
                    disabled={busy}
                    onClick={() =>
                      guard(async () => {
                        await api.disconnect(workspaceId, box.id);
                        setMailboxes((list) => list.filter((x) => x.id !== box.id));
                        setMessages((list) => list.filter((m) => m.mailbox !== box.id));
                        setOpen(null);
                      })
                    }
                  >
                    {t(locale, "disconnect")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        {mailboxes.length > 0 && <p className="text-xs text-muted">{t(locale, "disconnectHint")}</p>}
      </Card>

      {mailboxes.length > 0 && (
        <InboxSummary
          locale={locale}
          workspaceId={workspaceId}
          status={ai}
          canUse={canConnect}
          onUsed={() => setAi((a) => ({ ...a, summaries_used: a.summaries_used + 1 }))}
        />
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card className="flex min-w-0 flex-col gap-3">
          <CardTitle>{t(locale, "inboxTitle")}</CardTitle>
          <form
            className="flex gap-2"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              reload();
            }}
          >
            <label htmlFor="mail-q" className="sr-only">
              {t(locale, "searchMail")}
            </label>
            <input
              id="mail-q"
              value={query}
              maxLength={100}
              placeholder={t(locale, "searchMail")}
              onChange={(e) => setQuery(e.target.value)}
              className={cn(controlClass, "h-9 min-w-0 flex-1 px-3 text-sm")}
            />
            <Button size="sm" variant="outline" type="submit">
              {t(locale, "search")}
            </Button>
          </form>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            <label className="flex items-center gap-2 text-sm text-fg-2">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--color-accent)]"
                checked={unread}
                onChange={(e) => {
                  setUnread(e.target.checked);
                  reload(query, e.target.checked, important);
                }}
              />
              {t(locale, "unreadOnly")}
            </label>
            <label className="flex items-center gap-2 text-sm text-fg-2">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--color-accent)]"
                checked={important}
                onChange={(e) => {
                  setImportant(e.target.checked);
                  reload(query, unread, e.target.checked);
                }}
              />
              {t(locale, "importantOnly")}
            </label>
          </div>
          {messages.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "inboxEmpty")}</p>
          ) : (
            <ul className="-mx-2 flex flex-col" aria-label={t(locale, "inboxTitle")}>
              {messages.map((m) => (
                <li key={m.id}>
                  <button
                    type="button"
                    onClick={() =>
                      guard(async () => {
                        setOpen(await api.message(workspaceId, m.id));
                        // On phones the reader sits below the list, so bring it into view.
                        if (window.innerWidth < 1024) {
                          document.getElementById("mail-reader")?.scrollIntoView({ block: "start" });
                        }
                      })
                    }
                    aria-current={open?.id === m.id ? "true" : undefined}
                    className={cn(
                      "flex w-full flex-col gap-0.5 rounded-lg px-2 py-2.5 text-left text-sm hover:bg-raised/60",
                      open?.id === m.id && "bg-raised",
                    )}
                  >
                    <span className="flex items-center gap-2">
                      {m.is_unread && <span className="h-2 w-2 shrink-0 rounded-full bg-accent" aria-hidden />}
                      <span className={cn("min-w-0 flex-1 truncate", m.is_unread ? "font-semibold text-fg-strong" : "text-fg")}>
                        {m.from_name || m.from_email}
                      </span>
                      <span className="shrink-0 text-xs text-muted">{when(m.received_at, locale)}</span>
                    </span>
                    <span className="truncate text-fg-2">{m.subject || "—"}</span>
                    <span className="truncate text-xs text-muted">{m.snippet}</span>
                    {m.important_reason && (
                      <span className="mt-1">
                        <Badge tone="accent">{m.important_reason}</Badge>
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card id="mail-reader" className="flex min-w-0 flex-col gap-3" aria-live="polite">
          {open ? (
            <article className="flex flex-col gap-3">
              <h2 className="font-display text-xl font-semibold text-fg-strong">{open.subject || "—"}</h2>
              <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
                <dt className="text-muted">{t(locale, "mailFrom")}</dt>
                <dd className="truncate text-fg">
                  {open.from_name} &lt;{open.from_email}&gt;
                </dd>
                <dt className="text-muted">{t(locale, "mailTo")}</dt>
                <dd className="truncate text-fg-2">{open.to}</dd>
                {open.cc && (
                  <>
                    <dt className="text-muted">{t(locale, "mailCc")}</dt>
                    <dd className="truncate text-fg-2">{open.cc}</dd>
                  </>
                )}
              </dl>
              {open.important_reason && (
                <p>
                  <Badge tone="accent">{open.important_reason}</Badge>
                </p>
              )}
              <div className="whitespace-pre-wrap break-words border-t border-line pt-3 text-[15px] leading-relaxed text-fg">
                {open.body_text || open.snippet}
              </div>
              <ReplyComposer
                key={open.id}
                locale={locale}
                workspaceId={workspaceId}
                message={open}
                status={ai}
                canUse={canConnect}
                onDraftUsed={() => setAi((a) => ({ ...a, drafts_used: a.drafts_used + 1 }))}
              />
            </article>
          ) : (
            <p className="text-sm text-muted">{t(locale, "selectMail")}</p>
          )}
        </Card>
      </div>
    </div>
  );
}
