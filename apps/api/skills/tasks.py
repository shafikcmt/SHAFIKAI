from celery import shared_task

from . import services


@shared_task
def run_scheduled_skills() -> int:
    return services.run_due_skills()
