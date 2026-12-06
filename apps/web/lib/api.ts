export type Health = { status: string; db: string; redis: string };

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export async function fetchHealth(baseUrl: string = API_BASE_URL): Promise<Health | null> {
  try {
    const res = await fetch(`${baseUrl}/api/health/`, { cache: "no-store" });
    return (await res.json()) as Health;
  } catch {
    return null;
  }
}

export function healthLabel(health: Health | null): string {
  return health?.status === "ok" ? "API: ok" : "API: unavailable";
}
