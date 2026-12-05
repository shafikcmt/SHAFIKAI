export type HealthState = "ok" | "degraded" | "unreachable";

export interface Health {
  state: HealthState;
  db?: string;
  redis?: string;
}

export function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
}

export function parseHealth(body: unknown): Health {
  if (typeof body !== "object" || body === null) return { state: "unreachable" };
  const b = body as Record<string, unknown>;
  const state: HealthState = b.status === "ok" ? "ok" : "degraded";
  return {
    state,
    db: typeof b.db === "string" ? b.db : undefined,
    redis: typeof b.redis === "string" ? b.redis : undefined,
  };
}

export async function fetchHealth(fetchImpl: typeof fetch = fetch): Promise<Health> {
  try {
    const res = await fetchImpl(`${apiBaseUrl()}/api/health/`, { cache: "no-store" });
    return parseHealth(await res.json());
  } catch {
    return { state: "unreachable" };
  }
}
