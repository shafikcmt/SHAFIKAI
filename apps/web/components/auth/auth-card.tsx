import Link from "next/link";

import { LanguageToggle } from "@/components/language-toggle";
import { BrandMark } from "@/components/ui/brand-mark";
import { brandName } from "@/lib/config";
import type { Locale } from "@/lib/i18n";

export function AuthCard({
  locale,
  title,
  subtitle,
  children,
  footer,
}: {
  locale: Locale;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-canvas px-4 py-10">
      <div className="mb-6 flex w-full max-w-md items-center justify-between">
        <Link href="/" className="flex items-center gap-3 font-display text-[17px] font-semibold tracking-wide text-fg-strong">
          <BrandMark />
          {brandName}
        </Link>
        <LanguageToggle locale={locale} />
      </div>
      <section className="w-full max-w-md rounded-[14px] border border-line bg-surface p-6 sm:p-8">
        <h1 className="text-2xl font-bold text-fg-strong">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
        <div className="mt-6">{children}</div>
      </section>
      {footer && <div className="mt-4 text-sm text-muted">{footer}</div>}
    </main>
  );
}
