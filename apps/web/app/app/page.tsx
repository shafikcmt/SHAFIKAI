import { redirect } from "next/navigation";

import { UsageCard } from "@/components/shell/usage-card";
import { Card, CardTitle } from "@/components/ui/card";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe, serverChatClient } from "@/lib/server-api";

export default async function AppHome() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const locale = await cookieLocale();
  const workspace = me.workspaces[0];
  const usage = workspace ? await (await serverChatClient()).usage(workspace.id) : null;
  const coming: { title: Parameters<typeof t>[1]; body: Parameters<typeof t>[1] }[] = [
    { title: "comingPa", body: "comingPaBody" },
    { title: "comingMail", body: "comingMailBody" },
  ];
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900" data-testid="greeting">
          {t(locale, "greeting")}, {me.user.name}
        </h1>
        <p className="mt-1 text-slate-600">{t(locale, "homeIntro")}</p>
      </div>
      {workspace && (
        <Card>
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-sm text-slate-500">{t(locale, "workspace")}</dt>
              <dd className="mt-1 font-semibold" data-testid="workspace-name">
                {workspace.name}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-slate-500">{t(locale, "role")}</dt>
              <dd className="mt-1 font-semibold">{workspace.role ? t(locale, `role_${workspace.role}`) : "-"}</dd>
            </div>
          </dl>
        </Card>
      )}
      {usage && <UsageCard locale={locale} usage={usage} />}
      <section>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">{t(locale, "comingTitle")}</h2>
        <div className="grid gap-4 md:grid-cols-2">
          {coming.map((c) => (
            <Card key={c.title}>
              <CardTitle className="text-base">{t(locale, c.title)}</CardTitle>
              <p className="mt-2 text-sm text-slate-600">{t(locale, c.body)}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
