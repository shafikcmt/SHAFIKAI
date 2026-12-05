import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchHealth } from "@/lib/health";

export const dynamic = "force-dynamic";

const brand = process.env.APP_BRAND_NAME ?? "Shafik AI";

export default async function Home() {
  const health = await fetchHealth();
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-6 p-8">
      <h1 className="text-3xl font-bold">{brand}</h1>
      <Card>
        <CardHeader>
          <CardTitle>System status</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          <p data-testid="api-health" className="text-lg">
            API: {health.state}
          </p>
          <div className="flex gap-2">
            <Badge variant={health.db === "ok" ? "success" : "outline"}>db: {health.db ?? "n/a"}</Badge>
            <Badge variant={health.redis === "ok" ? "success" : "outline"}>
              redis: {health.redis ?? "n/a"}
            </Badge>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
