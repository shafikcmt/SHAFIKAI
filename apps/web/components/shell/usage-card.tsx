import type { UsageSummary } from "@shafik/api-client";
import Link from "next/link";

import { Card, CardTitle } from "@/components/ui/card";
import { t, type Locale } from "@/lib/i18n";

function Meter({ label, used, limit, locale }: { label: string; used: number; limit: number; locale: Locale }) {
  const fmt = new Intl.NumberFormat(locale === "bn" ? "bn-BD" : "en-US");
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 100;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex justify-between text-sm">
        <span className="text-slate-600">{label}</span>
        <span className="font-medium text-slate-900">
          {fmt.format(used)} / {fmt.format(limit)} {t(locale, "tokens")}
        </span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-slate-100"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
      >
        <div className={pct >= 90 ? "h-full bg-red-500" : "h-full bg-indigo-500"} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function UsageCard({ locale, usage }: { locale: Locale; usage: UsageSummary }) {
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="text-base">{t(locale, "usageTitle")}</CardTitle>
        {usage.plan_name && (
          <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-800">
            {t(locale, "plan")}: {usage.plan_name}
          </span>
        )}
      </div>
      <Meter label={t(locale, "usageToday")} used={usage.used_today} limit={usage.daily_limit} locale={locale} />
      <Meter label={t(locale, "usageMonth")} used={usage.used_this_month} limit={usage.monthly_limit} locale={locale} />
      <Link
        href="/app/chat"
        className="inline-flex h-11 w-fit items-center rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white hover:bg-indigo-700"
      >
        {t(locale, "openChat")}
      </Link>
    </Card>
  );
}
