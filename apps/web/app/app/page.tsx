import { redirect } from "next/navigation";

import { UsageCard } from "@/components/shell/usage-card";
import { Card, CardTitle } from "@/components/ui/card";
import { t } from "@/lib/i18n";
import Link from "next/link";

import { cookieLocale, getMe, serverAgentClient, serverChatClient } from "@/lib/server-api";

export default async function AppHome() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const locale = await cookieLocale();
  const workspace = me.workspaces[0];
  const usage = workspace ? await (await serverChatClient()).usage(workspace.id) : null;
  const agent = await serverAgentClient();
  const [persona, pending, reminders] = workspace
    ? await Promise.all([
        agent.persona(workspace.id),
        agent.approvals(workspace.id, "pending"),
        agent.reminders(workspace.id, true),
      ])
    : [null, [], []];
  const coming: { title: Parameters<typeof t>[1]; body: Parameters<typeof t>[1] }[] = [
    { title: "comingMail", body: "comingMailBody" },
  ];
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-fg-strong" data-testid="greeting">
          {t(locale, "greeting")}, {me.user.name}
        </h1>
        <p className="mt-1 text-muted">{t(locale, "homeIntroPa")}</p>
      </div>
      {persona && (
        <Card className="flex flex-wrap items-center gap-5">
          <div
            aria-hidden
            className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-accent/60 bg-raised font-display text-xl font-bold text-accent"
          >
            {persona.name.charAt(0).toUpperCase()}
          </div>
          <div className="min-w-[10rem] flex-1">
            <div className="font-display text-lg font-semibold text-fg-strong" data-testid="pa-name">
              {persona.name} {t(locale, "paHello")}
            </div>
            <div className="mt-1 flex flex-wrap gap-4 text-sm text-muted">
              <Link href="/app/tasks" className="hover:text-fg">
                <span className="font-semibold text-accent-soft">{pending.length}</span> {t(locale, "pendingCount")}
              </Link>
              <Link href="/app/tasks" className="hover:text-fg">
                <span className="font-semibold text-accent-soft">{reminders.length}</span> {t(locale, "remindersTitle")}
              </Link>
            </div>
          </div>
          <Link
            href="/app/chat"
            className="inline-flex h-11 w-full items-center justify-center rounded-lg bg-accent px-4 text-sm font-semibold text-accent-fg hover:bg-accent-soft sm:w-auto"
          >
            {t(locale, "openChat")}
          </Link>
        </Card>
      )}
      {workspace && (
        <Card>
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-sm text-muted">{t(locale, "workspace")}</dt>
              <dd className="mt-1 font-semibold" data-testid="workspace-name">
                {workspace.name}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-muted">{t(locale, "role")}</dt>
              <dd className="mt-1 font-semibold">{workspace.role ? t(locale, `role_${workspace.role}`) : "-"}</dd>
            </div>
          </dl>
        </Card>
      )}
      {usage && <UsageCard locale={locale} usage={usage} />}
      <section>
        <h2 className="mb-3 text-lg font-semibold text-fg-strong">{t(locale, "comingTitle")}</h2>
        <div className="grid gap-4 md:grid-cols-1">
          {coming.map((c) => (
            <Card key={c.title}>
              <CardTitle className="text-base">{t(locale, c.title)}</CardTitle>
              <p className="mt-2 text-sm text-muted">{t(locale, c.body)}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
