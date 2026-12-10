import Link from "next/link";

import { AuthCard } from "@/components/auth/auth-card";
import { ForgotForm } from "@/components/auth/forgot-form";
import { t } from "@/lib/i18n";
import { cookieLocale } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function ForgotPasswordPage() {
  const locale = await cookieLocale();
  return (
    <AuthCard
      locale={locale}
      title={t(locale, "forgotTitle")}
      subtitle={t(locale, "forgotSubtitle")}
      footer={
        <Link href="/login" className="font-semibold text-accent-soft">
          {t(locale, "backToLogin")}
        </Link>
      }
    >
      <ForgotForm locale={locale} />
    </AuthCard>
  );
}
