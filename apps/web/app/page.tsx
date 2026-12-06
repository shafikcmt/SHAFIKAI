import { Suspense } from "react";
import { connection } from "next/server";

import { HealthStatus } from "@/components/health-status";
import { fetchHealth } from "@/lib/api";

async function Health() {
  await connection(); // request-time data: never prerender health
  const health = await fetchHealth(process.env.API_INTERNAL_URL);
  return <HealthStatus health={health} />;
}

export default function Home() {
  const brand = process.env.APP_BRAND_NAME ?? "Shafik AI";
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6">
      <h1 className="text-3xl font-semibold">{brand}</h1>
      <Suspense fallback={<p className="text-sm text-zinc-600">Checking API…</p>}>
        <Health />
      </Suspense>
    </main>
  );
}
