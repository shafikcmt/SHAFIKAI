import { redirect } from "next/navigation";

import { AiKeys } from "@/components/shell/ai-keys";
import { SettingsForm } from "@/components/shell/settings-form";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe, serverChatClient } from "@/lib/server-api";

export default async function SettingsPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const locale = await cookieLocale();
  const workspace = me.workspaces[0];
  const credentials = workspace ? await (await serverChatClient()).listCredentials(workspace.id) : [];
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-bold text-fg-strong">{t(locale, "settingsTitle")}</h1>
      <SettingsForm locale={locale} me={me} />
      {workspace && (
        <AiKeys
          locale={locale}
          workspaceId={workspace.id}
          canManage={workspace.role === "owner" || workspace.role === "admin"}
          initial={credentials}
        />
      )}
    </div>
  );
}
