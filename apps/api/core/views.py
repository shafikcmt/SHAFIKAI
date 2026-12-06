import redis
from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


def _check_db() -> str:
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        return "ok"
    except Exception:
        return "error"


def _check_migrations() -> str:
    """A deploy that forgot `migrate` serves 500s while liveness still looks fine: surface it."""
    try:
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        return (
            "ok" if not executor.migration_plan(executor.loader.graph.leaf_nodes()) else "pending"
        )
    except Exception:
        return "error"


def _check_redis() -> str:
    try:
        redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2).ping()
        return "ok"
    except Exception:
        return "error"


def _check_worker() -> str:
    import time

    from django.core.cache import cache

    beat = cache.get("worker-heartbeat")
    if beat is None or time.time() - beat > settings.WORKER_HEARTBEAT_MAX_AGE_SECONDS:
        return "stale"
    return "ok"


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    db, rd = _check_db(), _check_redis()
    body = {"db": db, "redis": rd}
    ok = db == "ok" and rd == "ok"
    if db == "ok":
        body["migrations"] = _check_migrations()
        ok = ok and body["migrations"] == "ok"
    if settings.HEALTH_REQUIRE_WORKER:
        body["worker"] = _check_worker()
        ok = ok and body["worker"] == "ok"
    body["status"] = "ok" if ok else "degraded"
    return Response(body, status=200 if ok else 503)
