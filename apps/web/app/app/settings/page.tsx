import { redirect } from "next/navigation";

import { SettingsForm } from "@/components/shell/settings-form";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe } from "@/lib/server-api";

export default async function SettingsPage() {
  // Layout and page render in parallel, so the page checks the session too.
  const me = await getMe();
  if (!me) redirect("/login");
  const locale = await cookieLocale();
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-bold text-slate-900">{t(locale, "settingsTitle")}</h1>
      <SettingsForm locale={locale} me={me} />
    </div>
  );
}
