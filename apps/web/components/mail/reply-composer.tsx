"use client";

import { ApiError, createMailClient, type MailAiStatus, type MailDetail, type MailDraft, type MailLanguage } from "@shafik/api-client";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

import { fill } from "./inbox-summary";

const api = createMailClient();

/** Ask the AI for a reply, edit it, and send it. Sending always needs a second, explicit click. */
export function ReplyComposer({
  locale,
  workspaceId,
  message,
  status,
  canUse,
  onDraftUsed,
}: {
  locale: Locale;
  workspaceId: string;
  message: MailDetail;
  status: MailAiStatus;
  canUse: boolean;
  onDraftUsed: () => void;
}) {
  const [draft, setDraft] = useState<MailDraft | null>(message.draft);
  const [instructions, setInstructions] = useState("");
  const [language, setLanguage] = useState<MailLanguage | "">("");
  const [fields, setFields] = useState(() => ({
    to: message.draft?.to ?? "",
    cc: message.draft?.cc ?? "",
    subject: message.draft?.subject ?? "",
    body: message.draft?.body ?? "",
  }));
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(draft?.last_error || null);
  const [sent, setSent] = useState(false);

  if (!canUse) return null;

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  const set = (key: keyof typeof fields) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setFields((f) => ({ ...f, [key]: e.target.value }));

  return (
    <section className="flex flex-col gap-3 border-t border-line pt-4" aria-labelledby="reply-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="reply-title" className="font-display text-base font-semibold text-fg-strong">
          {t(locale, "draftTitle")}
        </h3>
        {draft?.ai_written && <Badge tone="accent">{t(locale, "aiWritten")}</Badge>}
      </div>
      {sent && <FormAlert tone="success">{t(locale, "mailSent")}</FormAlert>}
      {error && <FormAlert>{error}</FormAlert>}

      {!draft ? (
        <>
          <p className="text-sm text-muted">{t(locale, "draftIntro")}</p>
          {!status.private_model_ok ? (
            <p className="text-sm text-muted">{t(locale, "privateModelNeeded")}</p>
          ) : (
            <form
              className="flex flex-col gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                guard(async () => {
                  const made = await api.draftReply(workspaceId, message.id, { instructions, language });
                  setDraft(made);
                  setFields({ to: made.to, cc: made.cc, subject: made.subject, body: made.body });
                  setSent(false);
                  onDraftUsed();
                });
              }}
            >
              <div className="flex flex-col gap-1.5">
                <label htmlFor="draft-instructions" className="text-sm font-medium text-fg">
                  {t(locale, "draftInstructions")}
                </label>
                <textarea
                  id="draft-instructions"
                  rows={2}
                  maxLength={500}
                  value={instructions}
                  placeholder={t(locale, "draftInstructionsHint")}
                  onChange={(e) => setInstructions(e.target.value)}
                  className={cn(controlClass, "px-3 py-2 text-base")}
                />
              </div>
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                <label htmlFor="draft-language" className="sr-only">
                  {t(locale, "language")}
                </label>
                <select
                  id="draft-language"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as MailLanguage | "")}
                  className={cn(controlClass, "h-11 px-3 text-base sm:w-52")}
                >
                  <option value="">{t(locale, "langAuto")}</option>
                  <option value="en">{t(locale, "langEnglish")}</option>
                  <option value="bn">{t(locale, "langBangla")}</option>
                </select>
                <Button type="submit" disabled={busy}>
                  {busy ? t(locale, "working") : t(locale, "draftWithAi")}
                </Button>
              </div>
              <p className="text-xs text-muted">
                {fill(t(locale, "usedOfLimit"), { used: status.drafts_used, limit: status.drafts_limit })}
              </p>
            </form>
          )}
        </>
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setConfirming(true);
          }}
        >
          <p className="text-xs text-muted">
            {t(locale, "draftFrom")}: <span className="text-fg-2">{draft.mailbox_email}</span>
          </p>
          <Field id="draft-to" label={t(locale, "mailTo")} value={fields.to} onChange={set("to")} required maxLength={2000} />
          <Field id="draft-cc" label={t(locale, "mailCc")} value={fields.cc} onChange={set("cc")} maxLength={2000} />
          <Field id="draft-subject" label={t(locale, "draftSubject")} value={fields.subject} onChange={set("subject")} maxLength={500} />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="draft-body" className="text-sm font-medium text-fg">
              {t(locale, "draftBody")}
            </label>
            <textarea
              id="draft-body"
              rows={9}
              required
              value={fields.body}
              onChange={set("body")}
              className={cn(controlClass, "px-3 py-2 text-[15px] leading-relaxed")}
            />
          </div>
          {confirming ? (
            <div className="flex flex-col gap-2 rounded-lg border border-accent/40 bg-accent/5 p-3 sm:flex-row sm:items-center" role="group">
              <p className="min-w-0 flex-1 break-words text-sm text-fg">{fill(t(locale, "confirmSendTo"), { to: fields.to })}</p>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    guard(async () => {
                      await api.sendDraft(workspaceId, draft.id, fields);
                      setDraft(null);
                      setConfirming(false);
                      setSent(true);
                      setInstructions("");
                    })
                  }
                >
                  {busy ? t(locale, "working") : t(locale, "confirmSend")}
                </Button>
                <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>
                  {t(locale, "cancel")}
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button type="submit" disabled={busy}>
                {t(locale, "sendMail")}
              </Button>
              <Button
                type="button"
                variant="ghost"
                disabled={busy}
                onClick={() =>
                  guard(async () => {
                    await api.discardDraft(workspaceId, draft.id);
                    setDraft(null);
                  })
                }
              >
                {t(locale, "discardDraft")}
              </Button>
            </div>
          )}
        </form>
      )}
    </section>
  );
}
