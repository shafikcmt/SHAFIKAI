import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { LoginForm } from "@/components/auth/login-form";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe } from "@/lib/server-api";
import { safeNext } from "@/lib/utils";

export const dynamic = "force-dynamic";

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const next = safeNext((await searchParams).next);
  if (await getMe()) redirect(next);
  const locale = await cookieLocale();
  return (
    <AuthCard
      locale={locale}
      title={t(locale, "loginTitle")}
      subtitle={t(locale, "loginSubtitle")}
      footer={
        <>
          {t(locale, "noAccount")}{" "}
          <Link href="/signup" className="font-semibold text-accent-soft">
            {t(locale, "signupTitle")}
          </Link>
        </>
      }
    >
      <LoginForm locale={locale} next={next} />
    </AuthCard>
  );
}
