import { formatMoney } from "@shafik/api-client";
import { notFound, redirect } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { controlClass } from "@/components/ui/field";
import { t, type Locale, type MessageKey } from "@/lib/i18n";
import { cookieLocale, getMe, serverPlatformClient } from "@/lib/server-api";
import { cn } from "@/lib/utils";

/** Micro-USD (integer) → "$0.0123". AI costs are tiny per call, so small sums keep 4 decimals. */
function usd(micros: number): string {
  return `$${(micros / 1_000_000).toFixed(micros >= 10_000_000 ? 2 : 4)}`;
}

function Kpi({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-1 font-display text-2xl font-semibold tabular-nums text-fg-strong" data-testid={testId}>
        {value}
      </p>
    </div>
  );
}

const COLUMNS: MessageKey[] = ["colUser", "colPlan", "colCalls", "colTokens", "colCost", "colPaid", "colJoined"];

export default async function AdminPage({ searchParams }: { searchParams: Promise<{ q?: string }> }) {
  const me = await getMe();
  if (!me) redirect("/login");
  if (!me.user.is_staff) notFound();
  const locale: Locale = await cookieLocale();
  const { q = "" } = await searchParams;
  const data = await (await serverPlatformClient()).overview(q);
  const n = (v: number) => v.toLocaleString(locale === "bn" ? "bn-BD" : "en-US");
  const paidSubs = (data.totals.subscriptions.active ?? 0) + (data.totals.subscriptions.trial ?? 0);
  const revenue =
    data.totals.revenue.map((r) => formatMoney(r.amount_minor, r.currency, locale)).join(" + ") || "—";

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-fg-strong">{t(locale, "adminTitle")}</h1>
        <p className="mt-1 text-sm text-muted">{t(locale, "adminIntro")}</p>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Kpi label={t(locale, "kpiUsers")} value={n(data.totals.users)} testId="kpi-users" />
        <Kpi label={t(locale, "kpiActiveSubs")} value={n(paidSubs)} />
        <Kpi label={t(locale, "kpiRevenue")} value={revenue} />
        <Kpi label={t(locale, "kpiAiCalls")} value={n(data.totals.ai_calls)} />
        <Kpi label={t(locale, "kpiAiCost")} value={usd(data.totals.platform_ai_cost_micros)} />
        <Kpi label={t(locale, "kpiWorkspaces")} value={n(data.totals.workspaces)} />
      </div>
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>{t(locale, "kpiUsers")}</CardTitle>
          <form className="flex w-full gap-2 sm:w-auto" role="search">
            <label htmlFor="admin-q" className="sr-only">
              {t(locale, "searchUsers")}
            </label>
            <input
              id="admin-q"
              name="q"
              defaultValue={q}
              maxLength={100}
              placeholder={t(locale, "searchUsers")}
              className={cn(controlClass, "h-9 min-w-0 flex-1 px-3 text-sm sm:w-64")}
            />
            <Button size="sm" variant="outline" type="submit">
              {t(locale, "search")}
            </Button>
          </form>
        </div>
        {data.users.length === 0 ? (
          <p className="text-sm text-muted">{t(locale, "noUsers")}</p>
        ) : (
          <div className="-mx-2 overflow-x-auto px-2">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted">
                  {COLUMNS.map((c, i) => (
                    <th key={c} scope="col" className={cn("px-2 py-2 font-medium", i >= 2 && i <= 5 && "text-right")}>
                      {t(locale, c)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.users.map((u) => (
                  <tr key={u.id}>
                    <td className="max-w-[220px] px-2 py-2.5">
                      <div className="truncate font-medium text-fg-strong">{u.name || "—"}</div>
                      <div className="truncate text-xs text-muted">{u.email}</div>
                    </td>
                    <td className="px-2 py-2.5 text-fg-2">{u.plan}</td>
                    <td className="px-2 py-2.5 text-right tabular-nums">{n(u.ai_calls)}</td>
                    <td className="px-2 py-2.5 text-right tabular-nums">{n(u.tokens)}</td>
                    <td className="px-2 py-2.5 text-right tabular-nums">{usd(u.ai_cost_micros)}</td>
                    <td className="px-2 py-2.5 text-right tabular-nums">
                      {Object.entries(u.paid)
                        .map(([cur, amt]) => formatMoney(amt, cur, locale))
                        .join(" + ") || "—"}
                    </td>
                    <td className="px-2 py-2.5 text-muted">
                      {new Date(u.joined).toLocaleDateString(locale === "bn" ? "bn-BD" : "en-GB")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
