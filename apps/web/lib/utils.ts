import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Where to go after login: only a page inside the app, never another site. */
export function safeNext(raw: string | null | undefined): string {
  const value = raw ?? "";
  return /^\/app(\/[A-Za-z0-9/_-]*)?(\?[A-Za-z0-9=&_-]*)?$/.test(value) ? value : "/app";
}
