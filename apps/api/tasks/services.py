from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.utils import timezone

from agents.models import Approval

from .models import Digest, DigestSetting, Reminder


def setting_for(workspace, user) -> DigestSetting:
    setting, _ = DigestSetting.objects.get_or_create(workspace=workspace, user=user)
    return setting


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def mark_due(now: datetime | None = None) -> int:
    now = now or timezone.now()
    return Reminder.objects.filter(status=Reminder.Status.SCHEDULED, due_at__lte=now).update(
        status=Reminder.Status.DUE, updated_at=now
    )


def build_digest(setting: DigestSetting, now: datetime | None = None) -> Digest:
    """A plain daily brief from the user's own data. No AI call, so no usage is spent."""
    now = now or timezone.now()
    local = now.astimezone(_zone(setting.timezone))
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(hour=23, minute=59, second=59)
    reminders = Reminder.objects.for_workspace(setting.workspace).filter(
        user=setting.user,
        status__in=[Reminder.Status.SCHEDULED, Reminder.Status.DUE],
        due_at__lte=end,
    )
    pending = Approval.objects.for_workspace(setting.workspace).filter(
        user=setting.user, status=Approval.Status.PENDING
    )
    content = {
        "reminders": [{"text": r.text, "due_at": r.due_at.isoformat()} for r in reminders[:20]],
        "pending_approvals": pending.count(),
    }
    return Digest.objects.create(
        workspace=setting.workspace, user=setting.user, for_date=local.date(), content=content
    )


def run_due_digests(now: datetime | None = None) -> int:
    """Build today's digest for every enabled user whose local hour has arrived."""
    now = now or timezone.now()
    built = 0
    for setting in DigestSetting.objects.filter(enabled=True).select_related("workspace", "user"):
        local = now.astimezone(_zone(setting.timezone))
        if local.hour < setting.hour or setting.last_sent_on == local.date():
            continue
        with transaction.atomic():
            locked = DigestSetting.objects.select_for_update().get(pk=setting.pk)
            if locked.last_sent_on == local.date():
                continue
            build_digest(locked, now)
            locked.last_sent_on = local.date()
            locked.save(update_fields=["last_sent_on", "updated_at"])
            built += 1
    return built
