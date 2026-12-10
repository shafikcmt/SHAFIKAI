/** Connected calendars and upcoming events. Private to the user who connected them. */
import { request, type ClientOptions } from "./auth";

export interface CalendarAccount {
  id: string;
  provider: "google";
  email: string;
  status: "active" | "needs_reconnect";
  last_error: string;
  created_at: string;
}

export interface CalendarEvent {
  id: string;
  account: string;
  title: string;
  /** ISO date-time with offset, or YYYY-MM-DD for all-day events. */
  start: string;
  end: string;
  all_day: boolean;
  location: string;
  link: string;
}

export interface CalendarOverview {
  configured: boolean;
  accounts: CalendarAccount[];
  events: CalendarEvent[];
  problems: string[];
}

export interface EventInput {
  title: string;
  start: string;
  end: string;
  location?: string;
  description?: string;
  account?: string;
}

/** ISO 8601 with the browser's own UTC offset, e.g. 2026-12-11T10:00:00+06:00. */
export function localIso(date: Date): string {
  const pad = (n: number) => String(Math.abs(n)).padStart(2, "0");
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:00` +
    `${sign}${pad(Math.trunc(offset / 60))}:${pad(offset % 60)}`
  );
}

export function createCalendarClient(opts: ClientOptions = {}) {
  const base = (id: string) => `/api/workspaces/${id}/calendar`;
  return {
    overview: (wsId: string) => request<CalendarOverview>("GET", `${base(wsId)}/`, undefined, opts),
    connect: (wsId: string) => request<{ url: string }>("POST", `${base(wsId)}/connect/`, undefined, opts),
    disconnect: (wsId: string, id: string) =>
      request<void>("DELETE", `${base(wsId)}/accounts/${id}/`, undefined, opts),
    createEvent: (wsId: string, input: EventInput) =>
      request<CalendarEvent>("POST", `${base(wsId)}/events/`, input, opts),
  };
}
