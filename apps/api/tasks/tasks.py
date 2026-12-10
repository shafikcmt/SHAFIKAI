from celery import shared_task

from . import services


@shared_task
def mark_due_reminders() -> int:
    return services.mark_due()


@shared_task
def build_daily_digests() -> int:
    return services.run_due_digests()
