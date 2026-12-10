import { redirect } from "next/navigation";

import { LanguageToggle } from "@/components/language-toggle";
import { LogoutButton } from "@/components/shell/logout-button";
import { Nav } from "@/components/shell/nav";
import { brandName } from "@/lib/config";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const me = await getMe();
  if (!me) redirect("/login");
  const locale = await cookieLocale();
  const workspace = me.workspaces[0];

  return (
    <div className="flex min-h-screen flex-wrap bg-slate-50">
      <aside className="flex w-full flex-col gap-6 bg-slate-900 px-4 py-6 text-slate-200 md:min-h-screen md:w-64">
        <div className="flex items-center gap-2 px-2 font-bold text-white">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500">{brandName.charAt(0)}</span>
          {brandName}
        </div>
        <nav aria-label="Main">
          <Nav locale={locale} />
        </nav>
        <div className="mt-auto flex flex-col gap-3 border-t border-slate-800 pt-4">
          <div className="px-1 text-sm">
            <div className="font-medium text-white">{me.user.name}</div>
            <div className="truncate text-xs text-slate-400">{me.user.email}</div>
            {workspace && <div className="mt-1 truncate text-xs text-slate-400">{workspace.name}</div>}
          </div>
          <LogoutButton label={t(locale, "logout")} />
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-end gap-3 border-b border-slate-200 bg-white px-6 py-3">
          <LanguageToggle locale={locale} />
        </header>
        <div className="mx-auto max-w-5xl p-6">{children}</div>
      </div>
    </div>
  );
}
