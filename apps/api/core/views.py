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


def _check_redis() -> str:
    try:
        redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2).ping()
        return "ok"
    except Exception:
        return "error"


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    db, rd = _check_db(), _check_redis()
    ok = db == "ok" and rd == "ok"
    return Response(
        {"status": "ok" if ok else "degraded", "db": db, "redis": rd}, status=200 if ok else 503
    )
