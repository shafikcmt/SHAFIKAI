"use client";

import { ApiError, createMailClient, type InboxSummary as Summary, type MailAiStatus, type MailLanguage } from "@shafik/api-client";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createMailClient();

export function fill(text: string, vars: Record<string, string | number>): string {
  return Object.entries(vars).reduce((out, [key, value]) => out.replaceAll(`{${key}}`, String(value)), text);
}

export function LanguagePicker({
  locale,
  value,
  onChange,
  label,
}: {
  locale: Locale;
  value: MailLanguage;
  onChange: (value: MailLanguage) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border border-line p-0.5">
      {(["en", "bn"] as const).map((lang) => (
        <button
          key={lang}
          type="button"
          role="radio"
          aria-checked={value === lang}
          onClick={() => onChange(lang)}
          className={cn(
            "h-8 rounded-md px-3 text-sm transition-colors",
            value === lang ? "bg-raised font-medium text-fg-strong" : "text-muted hover:text-fg",
          )}
        >
          {t(locale, lang === "en" ? "langEnglish" : "langBangla")}
        </button>
      ))}
    </div>
  );
}

export function InboxSummary({
  locale,
  workspaceId,
  status,
  canUse,
  onUsed,
}: {
  locale: Locale;
  workspaceId: string;
  status: MailAiStatus;
  canUse: boolean;
  onUsed: () => void;
}) {
  const [language, setLanguage] = useState<MailLanguage>(locale === "bn" ? "bn" : "en");
  const [result, setResult] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const blocked = !status.private_model_ok;

  async function run() {
    setError(null);
    setBusy(true);
    try {
      const summary = await api.summarize(workspaceId, language);
      setResult(summary);
      if (summary.count > 0) onUsed();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="max-w-xl">
          <CardTitle>{t(locale, "mailAiTitle")}</CardTitle>
          <p className="mt-1 text-sm text-muted">{t(locale, "mailAiIntro")}</p>
        </div>
        {canUse && (
          <div className="flex flex-wrap items-center gap-2">
            <LanguagePicker locale={locale} value={language} onChange={setLanguage} label={t(locale, "language")} />
            <Button size="sm" disabled={busy || blocked} onClick={run}>
              {busy ? t(locale, "working") : t(locale, "summarize")}
            </Button>
          </div>
        )}
      </div>
      {blocked ? (
        <p className="text-sm text-muted">{t(locale, "privateModelNeeded")}</p>
      ) : (
        <p className="text-xs text-muted">
          {fill(t(locale, "usedOfLimit"), { used: status.summaries_used, limit: status.summaries_limit })}
        </p>
      )}
      {error && <FormAlert>{error}</FormAlert>}
      {result &&
        (result.count === 0 ? (
          <p className="text-sm text-muted">{t(locale, "summaryNone")}</p>
        ) : (
          <div className="rounded-lg border border-line bg-surface-2/60 p-4" aria-live="polite">
            <div className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-fg">{result.summary}</div>
            <p className="mt-3 text-xs text-muted">{fill(t(locale, "summaryBasedOn"), { n: result.count })}</p>
          </div>
        ))}
    </Card>
  );
}
