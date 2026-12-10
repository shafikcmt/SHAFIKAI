import "server-only";

import { ApiError, createClient, type Me } from "@shafik/api-client";
import { cookies } from "next/headers";

import { apiBaseUrl } from "@/lib/config";
import { isLocale, LOCALE_COOKIE, type Locale } from "@/lib/i18n";

/** API client for server components: talks to Django directly and forwards the user's cookies. */
export async function serverClient() {
  const store = await cookies();
  const cookieHeader = store
    .getAll()
    .map((c) => `${c.name}=${encodeURIComponent(c.value)}`)
    .join("; ");
  return createClient({ baseUrl: apiBaseUrl(), cookieHeader });
}

/** Current user, or null when not logged in. Other API errors are thrown. */
export async function getMe(): Promise<Me | null> {
  try {
    return await (await serverClient()).me();
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) return null;
    throw err;
  }
}

export async function cookieLocale(): Promise<Locale> {
  const value = (await cookies()).get(LOCALE_COOKIE)?.value;
  return isLocale(value) ? value : "en";
}
