from celery import shared_task

from .services import sweep


@shared_task
def sweep_subscriptions() -> int:
    return sweep()
