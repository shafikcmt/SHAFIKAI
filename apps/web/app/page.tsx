import { getHealth } from "@shafik/api-client";
import Link from "next/link";

import { HealthStatus } from "@/components/health-status";
import { apiBaseUrl, brandName } from "@/lib/config";
import { t } from "@/lib/i18n";
import { cookieLocale } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function Home() {
  const result = await getHealth(apiBaseUrl());
  const locale = await cookieLocale();
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col items-center justify-center gap-6 p-6">
      <div className="text-center">
        <h1 className="text-3xl font-bold text-fg-strong">{brandName}</h1>
        <p className="mt-2 text-muted">
          {t("en", "tagline")} · {t("bn", "tagline")}
        </p>
      </div>
      <div className="flex gap-3">
        <Link href="/signup" className="rounded-lg bg-accent px-5 py-3 text-sm font-semibold text-accent-fg hover:bg-accent-soft">
          {t(locale, "signupButton")}
        </Link>
        <Link href="/login" className="rounded-lg border border-line-strong bg-surface-2 px-5 py-3 text-sm font-semibold text-fg hover:bg-raised">
          {t(locale, "loginButton")}
        </Link>
      </div>
      <HealthStatus result={result} />
    </main>
  );
}
