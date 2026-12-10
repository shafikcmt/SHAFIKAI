"use client";

import { ApiError, createCalendarClient, localIso, type CalendarEvent, type CalendarOverview } from "@shafik/api-client";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field, FormAlert } from "@/components/ui/field";
import { t, type Locale } from "@/lib/i18n";

const api = createCalendarClient();

/** Day key in the browser's time zone; all-day events already carry a plain date. */
function dayKey(event: CalendarEvent): string {
  if (event.all_day) return event.start;
  return localIso(new Date(event.start)).slice(0, 10);
}

function dayLabel(key: string, locale: Locale): string {
  const [y, m, d] = key.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const today = new Date();
  const tomorrow = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1);
  if (date.toDateString() === today.toDateString()) return t(locale, "today");
  if (date.toDateString() === tomorrow.toDateString()) return t(locale, "tomorrow");
  return date.toLocaleDateString(locale === "bn" ? "bn-BD" : "en-GB", { weekday: "long", day: "numeric", month: "long" });
}

function timeRange(event: CalendarEvent, locale: Locale): string {
  if (event.all_day) return t(locale, "allDay");
  const fmt = (iso: string) =>
    new Date(iso).toLocaleTimeString(locale === "bn" ? "bn-BD" : "en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${fmt(event.start)} – ${fmt(event.end)}`;
}

function defaultDate(): string {
  return localIso(new Date()).slice(0, 10);
}

export function CalendarApp({
  locale,
  workspaceId,
  canEdit,
  initial,
  outcome,
  reason,
}: {
  locale: Locale;
  workspaceId: string;
  canEdit: boolean;
  initial: CalendarOverview;
  outcome: "connected" | "denied" | "error" | null;
  reason: string;
}) {
  const [data, setData] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ title: "", date: defaultDate(), from: "10:00", to: "11:00", location: "" });

  async function guard(fn: () => Promise<void>) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t(locale, "genericError"));
    } finally {
      setBusy(false);
    }
  }

  const groups = new Map<string, CalendarEvent[]>();
  for (const event of data.events) {
    const key = dayKey(event);
    groups.set(key, [...(groups.get(key) ?? []), event]);
  }
  const connected = data.accounts.length > 0;

  return (
    <div className="flex flex-col gap-6">
      {outcome && (
        <FormAlert tone={outcome === "connected" ? "success" : "error"}>
          {t(locale, `calendar_${outcome}`)}
          {reason ? ` ${reason}` : ""}
        </FormAlert>
      )}
      {error && <FormAlert>{error}</FormAlert>}
      {notice && <FormAlert tone="success">{notice}</FormAlert>}

      <Card className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="max-w-xl">
            <CardTitle>{t(locale, "calendarsTitle")}</CardTitle>
            <p className="mt-1 text-sm text-muted">{t(locale, "calendarIntro")}</p>
          </div>
          {canEdit && data.configured && (
            <Button
              disabled={busy}
              onClick={() =>
                guard(async () => {
                  const { url } = await api.connect(workspaceId);
                  window.location.assign(url);
                })
              }
            >
              {t(locale, "connectCalendar")}
            </Button>
          )}
        </div>
        {!data.configured && <p className="text-sm text-muted">{t(locale, "calendarNotConfigured")}</p>}
        {connected ? (
          <ul className="flex flex-col divide-y divide-line rounded-lg border border-line" aria-label={t(locale, "calendarsTitle")}>
            {data.accounts.map((account) => (
              <li key={account.id} className="flex flex-col gap-3 px-3 py-3 text-sm sm:flex-row sm:items-center">
                <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                  <span className="truncate font-medium text-fg-strong">{account.email}</span>
                  <Badge>Google</Badge>
                  <Badge tone={account.status === "active" ? "ok" : "error"}>
                    {t(locale, account.status === "active" ? "connected" : "needsReconnect")}
                  </Badge>
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy}
                  onClick={() =>
                    guard(async () => {
                      await api.disconnect(workspaceId, account.id);
                      setData(await api.overview(workspaceId));
                    })
                  }
                >
                  {t(locale, "disconnect")}
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">{t(locale, "noCalendars")}</p>
        )}
      </Card>

      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>{t(locale, "upcomingTitle")}</CardTitle>
          {canEdit && connected && !adding && (
            <Button size="sm" variant="outline" onClick={() => setAdding(true)}>
              {t(locale, "addEvent")}
            </Button>
          )}
        </div>

        {adding && (
          <form
            className="flex flex-col gap-4 rounded-lg border border-line bg-surface-2/40 p-4"
            onSubmit={(e) => {
              e.preventDefault();
              guard(async () => {
                const start = new Date(`${form.date}T${form.from}`);
                const end = new Date(`${form.date}T${form.to}`);
                await api.createEvent(workspaceId, {
                  title: form.title,
                  start: localIso(start),
                  end: localIso(end),
                  location: form.location || undefined,
                });
                setData(await api.overview(workspaceId));
                setAdding(false);
                setForm((f) => ({ ...f, title: "", location: "" }));
                setNotice(t(locale, "eventAdded"));
              });
            }}
          >
            <Field
              id="event-title"
              label={t(locale, "eventTitle")}
              value={form.title}
              required
              maxLength={300}
              onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
            />
            <div className="grid gap-4 sm:grid-cols-3">
              <Field id="event-date" type="date" label={t(locale, "eventDate")} value={form.date} required onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))} />
              <Field id="event-from" type="time" label={t(locale, "eventFrom")} value={form.from} required onChange={(e) => setForm((f) => ({ ...f, from: e.target.value }))} />
              <Field id="event-to" type="time" label={t(locale, "eventTo")} value={form.to} required onChange={(e) => setForm((f) => ({ ...f, to: e.target.value }))} />
            </div>
            <Field
              id="event-location"
              label={t(locale, "eventLocation")}
              value={form.location}
              maxLength={300}
              onChange={(e) => setForm((f) => ({ ...f, location: e.target.value }))}
            />
            <div className="flex gap-2">
              <Button type="submit" disabled={busy}>
                {busy ? t(locale, "working") : t(locale, "addEvent")}
              </Button>
              <Button type="button" variant="ghost" disabled={busy} onClick={() => setAdding(false)}>
                {t(locale, "cancel")}
              </Button>
            </div>
          </form>
        )}

        {data.problems.map((p) => (
          <FormAlert key={p}>{p}</FormAlert>
        ))}

        {groups.size === 0 ? (
          <p className="text-sm text-muted">{t(locale, connected ? "noEvents" : "connectToSeeEvents")}</p>
        ) : (
          <div className="flex flex-col gap-5">
            {[...groups.entries()].map(([key, events]) => (
              <section key={key} aria-labelledby={`day-${key}`}>
                <h3 id={`day-${key}`} className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
                  {dayLabel(key, locale)}
                </h3>
                <ul className="flex flex-col gap-2">
                  {events.map((event) => (
                    <li key={`${event.account}-${event.id}`} className="flex gap-3 rounded-lg border border-line bg-surface-2/40 px-3 py-2.5">
                      <span className="w-24 shrink-0 text-sm tabular-nums text-accent-soft sm:w-28">{timeRange(event, locale)}</span>
                      <div className="min-w-0 flex-1">
                        <p className="break-words text-sm font-medium text-fg-strong">
                          {event.link ? (
                            <a href={event.link} target="_blank" rel="noopener noreferrer" className="hover:underline">
                              {event.title}
                            </a>
                          ) : (
                            event.title
                          )}
                        </p>
                        {event.location && <p className="break-words text-xs text-muted">{event.location}</p>}
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
