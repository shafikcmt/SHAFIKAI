"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { t, type Locale, type MessageKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const items: { key: MessageKey; href?: string }[] = [
  { key: "navHome", href: "/app" },
  { key: "navChat", href: "/app/chat" },
  { key: "navMail" },
  { key: "navCalendar" },
  { key: "navTasks" },
  { key: "navSkills" },
  { key: "navBilling" },
  { key: "navSettings", href: "/app/settings" },
];

export function Nav({ locale }: { locale: Locale }) {
  const pathname = usePathname();
  return (
    <ul className="flex flex-col gap-1">
      {items.map((item) => {
        const label = t(locale, item.key);
        if (!item.href) {
          return (
            <li key={item.key} className="flex items-center justify-between rounded-lg px-3 py-2.5 text-sm text-slate-400">
              <span>{label}</span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-300">{t(locale, "soon")}</span>
            </li>
          );
        }
        const active = pathname === item.href;
        return (
          <li key={item.key}>
            <Link
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "block rounded-lg px-3 py-2.5 text-sm",
                active ? "bg-slate-800 font-medium text-white" : "text-slate-300 hover:bg-slate-800/60 hover:text-white",
              )}
            >
              {label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
