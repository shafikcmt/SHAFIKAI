import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { LoginForm } from "@/components/auth/login-form";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function LoginPage() {
  if (await getMe()) redirect("/app");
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
      <LoginForm locale={locale} />
    </AuthCard>
  );
}
