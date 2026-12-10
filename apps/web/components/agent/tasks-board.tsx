"use client";

import {
  ApiError,
  createAgentClient,
  type Approval,
  type DigestInfo,
  type Note,
  type Reminder,
} from "@shafik/api-client";
import { useState } from "react";

import { ApprovalActions } from "@/components/agent/tool-steps";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const api = createAgentClient();
const ZONES = ["Asia/Dhaka", "Asia/Kolkata", "Asia/Dubai", "Asia/Riyadh", "Europe/London", "America/New_York", "UTC"];

function when(iso: string, locale: Locale) {
  return new Intl.DateTimeFormat(locale === "bn" ? "bn-BD" : "en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

interface Props {
  locale: Locale;
  workspaceId: string;
  canEdit: boolean;
  approvals: Approval[];
  reminders: Reminder[];
  notes: Note[];
  digest: DigestInfo;
}

export function TasksBoard({ locale, workspaceId, canEdit, approvals, reminders: r0, notes: n0, digest }: Props) {
  const [reminders, setReminders] = useState(r0);
  const [notes, setNotes] = useState(n0);
  const [setting, setSetting] = useState(digest.setting);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setSaved(false);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-bold text-fg-strong">{t(locale, "tasksTitle")}</h1>
      {error && <FormAlert>{error}</FormAlert>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="flex flex-col gap-3">
          <CardTitle>{t(locale, "approvalsTitle")}</CardTitle>
          {approvals.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "approvalsEmpty")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {approvals.map((a) => (
                <li key={a.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-2 p-3">
                  <div className="flex items-center gap-2 text-sm">
                    <span className="rounded bg-raised px-1.5 py-0.5 font-mono text-[11px] uppercase text-violet">{a.risk}</span>
                    <span className="text-fg">{a.summary}</span>
                  </div>
                  {canEdit && <ApprovalActions locale={locale} workspaceId={workspaceId} approvalId={a.id} />}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="flex flex-col gap-3">
          <CardTitle>{t(locale, "remindersTitle")}</CardTitle>
          {reminders.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "remindersEmpty")}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
              {reminders.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-2 px-3 py-2.5 text-sm">
                  <div className="min-w-0 flex-1">
                    <div className="text-fg">{r.text}</div>
                    <div className="text-xs text-muted">{when(r.due_at, locale)}</div>
                  </div>
                  <Badge tone={r.status === "due" ? "error" : "neutral"}>{t(locale, `status_${r.status}`)}</Badge>
                  {canEdit && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        guard(async () => {
                          await api.setReminderStatus(workspaceId, r.id, "done");
                          setReminders((list) => list.filter((x) => x.id !== r.id));
                        })
                      }
                    >
                      {t(locale, "markDone")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="flex flex-col gap-3">
          <CardTitle>{t(locale, "notesTitle")}</CardTitle>
          {notes.length === 0 ? (
            <p className="text-sm text-muted">{t(locale, "notesEmpty")}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {notes.map((n) => (
                <li key={n.id} className="rounded-lg border border-line bg-surface-2 p-3 text-sm">
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-medium text-fg-strong">{n.title}</div>
                    {canEdit && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          guard(async () => {
                            await api.deleteNote(workspaceId, n.id);
                            setNotes((list) => list.filter((x) => x.id !== n.id));
                          })
                        }
                      >
                        {t(locale, "deleteKey")}
                      </Button>
                    )}
                  </div>
                  {n.body && <p className="mt-1 whitespace-pre-wrap text-muted">{n.body}</p>}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="flex flex-col gap-3">
          <CardTitle>{t(locale, "digestTitle")}</CardTitle>
          <p className="text-sm text-muted">{t(locale, "digestIntro")}</p>
          {saved && <FormAlert tone="success">{t(locale, "saved")}</FormAlert>}
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              guard(async () => {
                const res = await api.updateDigest(workspaceId, setting);
                setSetting(res.setting);
                setSaved(true);
              });
            }}
          >
            <label className="flex items-center gap-3 text-sm text-fg">
              <input
                type="checkbox"
                checked={setting.enabled}
                disabled={!canEdit}
                onChange={(e) => setSetting({ ...setting, enabled: e.target.checked })}
                className="h-5 w-5 accent-[var(--color-accent)]"
              />
              {t(locale, "digestOn")}
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <label htmlFor="digest-hour" className="text-sm font-medium text-fg">
                  {t(locale, "digestHour")}
                </label>
                <select
                  id="digest-hour"
                  value={setting.hour}
                  disabled={!canEdit}
                  onChange={(e) => setSetting({ ...setting, hour: Number(e.target.value) })}
                  className={cn(controlClass, "h-11 px-3 text-base")}
                >
                  {Array.from({ length: 24 }, (_, h) => (
                    <option key={h} value={h}>
                      {String(h).padStart(2, "0")}:00
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="digest-tz" className="text-sm font-medium text-fg">
                  {t(locale, "timezone")}
                </label>
                <select
                  id="digest-tz"
                  value={setting.timezone}
                  disabled={!canEdit}
                  onChange={(e) => setSetting({ ...setting, timezone: e.target.value })}
                  className={cn(controlClass, "h-11 px-3 text-base")}
                >
                  {[...new Set([setting.timezone, ...ZONES])].map((z) => (
                    <option key={z} value={z}>
                      {z}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {canEdit && (
              <div>
                <Button type="submit">{t(locale, "save")}</Button>
              </div>
            )}
          </form>
          {digest.latest && (
            <div className="rounded-lg border border-line bg-surface-2 p-3 text-sm">
              <div className="mb-1 font-medium text-fg-strong">
                {t(locale, "latestBrief")} · {digest.latest.for_date}
              </div>
              <ul className="list-disc pl-5 text-muted">
                {digest.latest.content.reminders.map((r, i) => (
                  <li key={i}>{r.text}</li>
                ))}
                <li>
                  {digest.latest.content.pending_approvals} {t(locale, "pendingCount")}
                </li>
              </ul>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
