import { Badge } from "@/components/ui/badge";
import { healthLabel, type Health } from "@/lib/api";

export function HealthStatus({ health }: { health: Health | null }) {
  return (
    <div className="flex flex-col items-center gap-3">
      <Badge variant={health?.status === "ok" ? "ok" : "error"} data-testid="api-health">
        {healthLabel(health)}
      </Badge>
      {health && (
        <p className="text-sm text-zinc-600">
          db: {health.db} · redis: {health.redis}
        </p>
      )}
    </div>
  );
}
