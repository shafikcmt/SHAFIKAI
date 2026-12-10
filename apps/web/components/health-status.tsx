import type { HealthResult } from "@shafik/api-client";

import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { t, type Locale } from "@/lib/i18n";

export function HealthStatus({ result, locale = "en" }: { result: HealthResult; locale?: Locale }) {
  const apiState = result.reachable ? result.health.status : t(locale, "unreachable");
  const rows = result.reachable
    ? [
        { label: t(locale, "database"), value: result.health.db },
        { label: t(locale, "cache"), value: result.health.redis },
      ]
    : [];

  return (
    <Card className="w-full max-w-md">
      <CardTitle>{t(locale, "systemStatus")}</CardTitle>
      <p className="mt-4 flex items-center justify-between text-base" data-testid="api-status">
        <span>
          {t(locale, "api")}: {apiState}
        </span>
        <Badge tone={apiState === "ok" ? "ok" : "error"}>{apiState === "ok" ? "●" : "!"}</Badge>
      </p>
      <dl className="mt-3 space-y-2 text-sm text-slate-600">
        {rows.map((row) => (
          <div key={row.label} className="flex justify-between">
            <dt>{row.label}</dt>
            <dd>
              <Badge tone={row.value === "ok" ? "ok" : "error"}>{row.value}</Badge>
            </dd>
          </div>
        ))}
      </dl>
      {!result.reachable && <p className="mt-3 text-sm text-red-700">{result.error}</p>}
    </Card>
  );
}
