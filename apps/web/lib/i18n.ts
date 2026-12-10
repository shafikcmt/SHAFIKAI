/**
 * Minimal message catalogue for M0. Every user-facing string lives here, keyed by locale,
 * so Bangla and English can be switched without touching components.
 */
export const locales = ["en", "bn"] as const;
export type Locale = (typeof locales)[number];

const messages = {
  en: {
    tagline: "Your personal AI assistant",
    systemStatus: "System status",
    api: "API",
    database: "Database",
    cache: "Cache",
    unreachable: "unreachable",
  },
  bn: {
    tagline: "আপনার ব্যক্তিগত AI সহকারী",
    systemStatus: "সিস্টেমের অবস্থা",
    api: "API",
    database: "ডাটাবেস",
    cache: "ক্যাশ",
    unreachable: "সংযোগ নেই",
  },
} satisfies Record<Locale, Record<string, string>>;

export type MessageKey = keyof (typeof messages)["en"];

export function t(locale: Locale, key: MessageKey): string {
  return messages[locale][key];
}
