import { getHealth } from "@shafik/api-client";

import { HealthStatus } from "@/components/health-status";
import { apiBaseUrl, brandName } from "@/lib/config";
import { t } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function Home() {
  const result = await getHealth(apiBaseUrl());
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col items-center justify-center gap-6 p-6">
      <div className="text-center">
        <h1 className="text-3xl font-bold text-slate-900">{brandName}</h1>
        <p className="mt-2 text-slate-600">
          {t("en", "tagline")} · {t("bn", "tagline")}
        </p>
      </div>
      <HealthStatus result={result} />
    </main>
  );
}
