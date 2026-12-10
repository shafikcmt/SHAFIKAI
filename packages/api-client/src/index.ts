export type ServiceState = "ok" | "error";

export interface HealthResponse {
  status: "ok" | "degraded";
  db: ServiceState;
  redis: ServiceState;
}

export type HealthResult =
  | { reachable: true; health: HealthResponse }
  | { reachable: false; error: string };

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** GET /api/health/. A 503 still carries a body describing which dependency failed. */
export async function getHealth(baseUrl: string, fetchImpl: FetchLike = fetch): Promise<HealthResult> {
  try {
    const res = await fetchImpl(`${baseUrl.replace(/\/$/, "")}/api/health/`, { cache: "no-store" });
    if (res.status !== 200 && res.status !== 503) {
      return { reachable: false, error: `HTTP ${res.status}` };
    }
    return { reachable: true, health: (await res.json()) as HealthResponse };
  } catch (err) {
    return { reachable: false, error: err instanceof Error ? err.message : "Network error" };
  }
}

export * from "./auth";
export * from "./chat";
export * from "./agent";
export * from "./skills";
export * from "./billing";
export * from "./mail";
export * from "./calendar";
export * from "./voice";
export * from "./devices";
