from celery import shared_task


@shared_task
def ping() -> str:
    return "pong"


@shared_task
def heartbeat() -> float:
    """Beat schedules this every minute; a worker runs it. /api/health/ reads the timestamp, so a
    dead beat, dead worker or broken broker is visible to uptime monitors."""
    import time

    from django.core.cache import cache

    now = time.time()
    cache.set("worker-heartbeat", now, 600)
    return now
