import { AuthCard } from "@/components/auth/auth-card";
import { ResetForm } from "@/components/auth/reset-form";
import { t } from "@/lib/i18n";
import { cookieLocale } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function ResetPasswordPage({
  searchParams,
}: {
  searchParams: Promise<{ uid?: string; token?: string }>;
}) {
  const locale = await cookieLocale();
  const { uid, token } = await searchParams;
  return (
    <AuthCard locale={locale} title={t(locale, "resetTitle")}>
      <ResetForm locale={locale} uid={uid} token={token} />
    </AuthCard>
  );
}
