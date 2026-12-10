import { redirect } from "next/navigation";

import { MailApp } from "@/components/mail/mail-app";
import { cookieLocale, getMe, serverMailClient } from "@/lib/server-api";

const OUTCOMES = ["connected", "denied", "error"] as const;
type Outcome = (typeof OUTCOMES)[number];

export default async function MailPage({
  searchParams,
}: {
  searchParams: Promise<{ mail?: string; reason?: string }>;
}) {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const workspace = me.workspaces[0];
  if (!workspace) redirect("/app");
  const locale = await cookieLocale();
  const { mail, reason } = await searchParams;
  const outcome = OUTCOMES.includes(mail as Outcome) ? (mail as Outcome) : null;
  const api = await serverMailClient();
  const [boxes, messages] = await Promise.all([api.mailboxes(workspace.id), api.messages(workspace.id)]);
  return (
    <MailApp
      locale={locale}
      workspaceId={workspace.id}
      canConnect={workspace.role !== "viewer"}
      configured={boxes.configured}
      initialMailboxes={boxes.mailboxes}
      initialMessages={messages}
      initialAi={boxes.ai}
      outcome={outcome}
      reason={outcome === "error" ? (reason ?? "").slice(0, 200) : ""}
    />
  );
}
