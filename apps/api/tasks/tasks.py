from celery import shared_task

from agents.models import Persona
from channels.tasks import deliver_digest

from .digest import build_digest
from .models import Digest


@shared_task
def send_daily_digests() -> int:
    """Create a digest for every workspace that opted in. Delivery channels arrive in M6."""
    count = 0
    for persona in Persona.objects.filter(digest_enabled=True).select_related("workspace"):
        digest = Digest.objects.create(workspace=persona.workspace, content=build_digest(persona))
        deliver_digest(persona, digest)
        count += 1
    return count
