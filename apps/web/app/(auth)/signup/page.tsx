import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { SignupForm } from "@/components/auth/signup-form";
import { t } from "@/lib/i18n";
import { cookieLocale, getMe } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function SignupPage() {
  if (await getMe()) redirect("/app");
  const locale = await cookieLocale();
  return (
    <AuthCard
      locale={locale}
      title={t(locale, "signupTitle")}
      subtitle={t(locale, "signupSubtitle")}
      footer={
        <>
          {t(locale, "haveAccount")}{" "}
          <Link href="/login" className="font-semibold text-accent-soft">
            {t(locale, "loginTitle")}
          </Link>
        </>
      }
    >
      <SignupForm locale={locale} />
    </AuthCard>
  );
}
