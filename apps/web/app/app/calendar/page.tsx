import { redirect } from "next/navigation";

import { CalendarApp } from "@/components/calendar/calendar-app";
import { cookieLocale, getMe, serverCalendarClient } from "@/lib/server-api";

const OUTCOMES = ["connected", "denied", "error"] as const;
type Outcome = (typeof OUTCOMES)[number];

export default async function CalendarPage({
  searchParams,
}: {
  searchParams: Promise<{ calendar?: string; reason?: string }>;
}) {
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const { calendar, reason } = await searchParams;
  const outcome = OUTCOMES.includes(calendar as Outcome) ? (calendar as Outcome) : null;
  const overview = await (await serverCalendarClient()).overview(workspace.id);
  return (
    <CalendarApp
      locale={locale}
      workspaceId={workspace.id}
      canEdit={workspace.role !== "viewer"}
      initial={overview}
      outcome={outcome}
      reason={outcome === "error" ? (reason ?? "").slice(0, 200) : ""}
    />
  );
}
