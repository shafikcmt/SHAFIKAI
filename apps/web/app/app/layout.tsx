import { redirect } from "next/navigation";

import { LanguageToggle } from "@/components/language-toggle";
import { LogoutButton } from "@/components/shell/logout-button";
import { Nav } from "@/components/shell/nav";
import { BrandMark } from "@/components/ui/brand-mark";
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
    <div className="flex min-h-screen flex-col bg-canvas md:flex-row">
      <aside className="flex flex-col gap-3 border-b border-line bg-surface px-4 py-4 text-fg-2 md:sticky md:top-0 md:h-screen md:w-64 md:shrink-0 md:gap-6 md:border-r md:border-b-0 md:py-6">
        <div className="flex items-center gap-3 px-2 font-display text-[17px] font-semibold tracking-wide text-fg-strong">
          <BrandMark />
          {brandName}
        </div>
        <nav aria-label="Main">
          <Nav locale={locale} isStaff={Boolean(me.user.is_staff)} />
        </nav>
        <div className="mt-auto hidden flex-col gap-3 border-t border-line pt-4 md:flex">
          <div className="px-1 text-sm">
            <div className="font-medium text-fg-strong">{me.user.name}</div>
            <div className="truncate text-xs text-muted">{me.user.email}</div>
            {workspace && <div className="mt-1 truncate text-xs text-muted">{workspace.name}</div>}
          </div>
          <LogoutButton label={t(locale, "logout")} />
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-end gap-3 border-b border-line bg-surface px-4 py-3 md:px-6">
          <LanguageToggle locale={locale} />
          <div className="md:hidden">
            <LogoutButton label={t(locale, "logout")} />
          </div>
        </header>
        <div className="mx-auto max-w-5xl p-4 md:p-6">{children}</div>
      </div>
    </div>
  );
}
