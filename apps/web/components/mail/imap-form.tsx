"use client";

import { ApiError, createMailClient, type Mailbox } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { controlClass, Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createMailClient();

/** Connect any other mailbox with an app password. Known providers fill the servers in. */
export function ImapForm({
  locale,
  workspaceId,
  onConnected,
  onCancel,
}: {
  locale: Locale;
  workspaceId: string;
  onConnected: (box: Mailbox) => void;
  onCancel: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [imapHost, setImapHost] = useState("");
  const [smtpHost, setSmtpHost] = useState("");
  const [smtpPort, setSmtpPort] = useState(465);
  const [username, setUsername] = useState("");
  const [known, setKnown] = useState(false);
  const [showServers, setShowServers] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function guess() {
    if (!email.includes("@")) return;
    try {
      const { settings } = await api.guessImap(workspaceId, email);
      setKnown(Boolean(settings));
      if (settings) {
        setImapHost(settings.imap_host);
        setSmtpHost(settings.smtp_host);
        setSmtpPort(settings.smtp_port);
      } else {
        setShowServers(true);
      }
    } catch {
      setShowServers(true);
    }
  }

  return (
    <form
      className="flex flex-col gap-4 rounded-lg border border-line bg-surface-2/40 p-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        setBusy(true);
        try {
          const box = await api.connectImap(workspaceId, {
            email,
            password,
            username: username || undefined,
            imap_host: imapHost || undefined,
            smtp_host: smtpHost || undefined,
            smtp_port: smtpPort,
          });
          setPassword("");
          onConnected(box);
        } catch (err) {
          setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
          setShowServers(true);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div>
        <h3 className="font-display text-base font-semibold text-fg-strong">{t(locale, "imapTitle")}</h3>
        <p className="mt-1 text-sm text-muted">{t(locale, "imapIntro")}</p>
      </div>
      {error && <FormAlert>{error}</FormAlert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          id="imap-email"
          type="email"
          label={t(locale, "email")}
          value={email}
          required
          autoComplete="email"
          onChange={(e) => setEmail(e.target.value)}
          onBlur={guess}
          hint={known ? t(locale, "imapKnown") : undefined}
        />
        <Field
          id="imap-password"
          type="password"
          label={t(locale, "appPassword")}
          value={password}
          required
          autoComplete="off"
          maxLength={200}
          onChange={(e) => setPassword(e.target.value)}
          hint={t(locale, "appPasswordHint")}
        />
      </div>
      {!showServers ? (
        <button
          type="button"
          className="self-start text-sm text-accent-soft underline-offset-4 hover:underline"
          onClick={() => setShowServers(true)}
        >
          {t(locale, "imapServers")}
        </button>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="imap-host" label={t(locale, "imapHost")} value={imapHost} maxLength={253} placeholder="imap.example.com" onChange={(e) => setImapHost(e.target.value)} />
          <Field id="smtp-host" label={t(locale, "smtpHost")} value={smtpHost} maxLength={253} placeholder="smtp.example.com" onChange={(e) => setSmtpHost(e.target.value)} />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="smtp-port" className="text-sm font-medium text-fg">
              {t(locale, "smtpPort")}
            </label>
            <select
              id="smtp-port"
              value={smtpPort}
              onChange={(e) => setSmtpPort(Number(e.target.value))}
              className={cn(controlClass, "h-11 px-3 text-base")}
            >
              <option value={465}>465 (SSL/TLS)</option>
              <option value={587}>587 (STARTTLS)</option>
            </select>
          </div>
          <Field
            id="imap-username"
            label={t(locale, "imapUsername")}
            value={username}
            maxLength={320}
            placeholder={email}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>
      )}
      <p className="text-xs text-muted">{t(locale, "imapSafety")}</p>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? t(locale, "working") : t(locale, "imapConnect")}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={onCancel}>
          {t(locale, "cancel")}
        </Button>
      </div>
    </form>
  );
}
