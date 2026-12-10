import "server-only";

import {
  ApiError,
  createAgentClient,
  createBillingClient,
  createChatClient,
  createClient,
  createCalendarClient,
  createDevicesClient,
  createMailClient,
  createPlatformClient,
  createSkillsClient,
  type Me,
} from "@shafik/api-client";
import { cookies } from "next/headers";

import { apiBaseUrl } from "@/lib/config";
import { isLocale, LOCALE_COOKIE, type Locale } from "@/lib/i18n";

/** API client for server components: talks to Django directly and forwards the user's cookies. */
async function serverOptions() {
  const store = await cookies();
  const cookieHeader = store
    .getAll()
    .map((c) => `${c.name}=${encodeURIComponent(c.value)}`)
    .join("; ");
  return { baseUrl: apiBaseUrl(), cookieHeader };
}

export async function serverClient() {
  return createClient(await serverOptions());
}

/** Persona, approvals, memory and task calls from server components. */
export async function serverAgentClient() {
  return createAgentClient(await serverOptions());
}

/** Plans, subscription and payments from server components. */
export async function serverBillingClient() {
  return createBillingClient(await serverOptions());
}

/** Staff-only platform overview from server components. */
export async function serverPlatformClient() {
  return createPlatformClient(await serverOptions());
}

/** Desktop devices from server components. */
export async function serverDevicesClient() {
  return createDevicesClient(await serverOptions());
}

/** Calendars from server components. */
export async function serverCalendarClient() {
  return createCalendarClient(await serverOptions());
}

/** Mailboxes and synced mail from server components. */
export async function serverMailClient() {
  return createMailClient(await serverOptions());
}

/** Skills, sample replies and knowledge base calls from server components. */
export async function serverSkillsClient() {
  return createSkillsClient(await serverOptions());
}

/** Chat, usage and API-key calls from server components. */
export async function serverChatClient() {
  return createChatClient(await serverOptions());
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
