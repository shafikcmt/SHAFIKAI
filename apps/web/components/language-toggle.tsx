"use client";

import { useRouter } from "next/navigation";

import { LOCALE_COOKIE, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function setLocaleCookie(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
}

export function LanguageToggle({ locale, className }: { locale: Locale; className?: string }) {
  const router = useRouter();
  const choose = (next: Locale) => {
    setLocaleCookie(next);
    router.refresh();
  };
  return (
    <div role="group" aria-label="Language" className={cn("inline-flex overflow-hidden rounded-lg border border-line text-sm", className)}>
      {(["en", "bn"] as const).map((l) => (
        <button
          key={l}
          type="button"
          aria-pressed={locale === l}
          onClick={() => choose(l)}
          className={cn("px-3 py-1.5", locale === l ? "bg-raised text-fg-strong" : "bg-transparent text-muted hover:text-fg")}
        >
          {l === "en" ? "EN" : "বাংলা"}
        </button>
      ))}
    </div>
  );
}
