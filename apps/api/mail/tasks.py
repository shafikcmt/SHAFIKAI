from celery import shared_task

from . import services
from .models import Mailbox


@shared_task
def sync_all_mailboxes() -> int:
    return services.sync_all()


@shared_task
def sync_one_mailbox(mailbox_id: str) -> int:
    mailbox = Mailbox.objects.filter(pk=mailbox_id, status=Mailbox.Status.ACTIVE).first()
    return services.sync_mailbox(mailbox) if mailbox else 0
