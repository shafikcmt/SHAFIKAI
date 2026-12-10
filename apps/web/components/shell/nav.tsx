"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { t, type Locale, type MessageKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const items: { key: MessageKey; href?: string }[] = [
  { key: "navHome", href: "/app" },
  { key: "navChat", href: "/app/chat" },
  { key: "navAssistant", href: "/app/assistant" },
  { key: "navTasks", href: "/app/tasks" },
  { key: "navMail", href: "/app/mail" },
  { key: "navCalendar", href: "/app/calendar" },
  { key: "navSkills", href: "/app/skills" },
  { key: "navDevices", href: "/app/devices" },
  { key: "navBilling", href: "/app/billing" },
  { key: "navSettings", href: "/app/settings" },
];

export function Nav({ locale, isStaff = false }: { locale: Locale; isStaff?: boolean }) {
  const pathname = usePathname();
  const visible = isStaff ? [...items, { key: "navAdmin" as MessageKey, href: "/app/admin" }] : items;
  return (
    <ul className="-mx-1 flex gap-1 overflow-x-auto px-1 md:mx-0 md:flex-col md:overflow-visible md:px-0">
      {visible.map((item) => {
        const label = t(locale, item.key);
        if (!item.href) {
          return (
            <li key={item.key} className="flex shrink-0 items-center justify-between gap-2 whitespace-nowrap rounded-lg px-3 py-2.5 text-sm text-muted">
              <span>{label}</span>
              <span className="rounded bg-raised px-1.5 py-0.5 text-[11px] text-fg-2">{t(locale, "soon")}</span>
            </li>
          );
        }
        const active = pathname === item.href;
        return (
          <li key={item.key} className="shrink-0">
            <Link
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "block whitespace-nowrap rounded-lg px-3 py-2.5 text-sm",
                active ? "bg-raised font-medium text-fg-strong" : "text-fg-2 hover:bg-raised/60 hover:text-fg-strong",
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
