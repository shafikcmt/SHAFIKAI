from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel


class Persona(WorkspaceScopedModel):
    """How a user's PA presents itself. One per user per workspace."""

    class Personality(models.TextChoices):
        FRIENDLY = "friendly", "Friendly"
        PROFESSIONAL = "professional", "Professional"
        CONCISE = "concise", "Short and direct"

    class Language(models.TextChoices):
        AUTO = "auto", "Match the user"
        EN = "en", "English"
        BN = "bn", "Bangla"

    class Voice(models.TextChoices):
        DEFAULT = "default", "Normal"
        CALM = "calm", "Calm"
        BRIGHT = "bright", "Bright"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=24, default="Tara")
    personality = models.CharField(
        max_length=16, choices=Personality.choices, default=Personality.FRIENDLY
    )
    language = models.CharField(max_length=8, choices=Language.choices, default=Language.AUTO)
    instructions = models.TextField(blank=True, max_length=1000)
    voice = models.CharField(
        max_length=32,
        choices=Voice.choices,
        default=Voice.DEFAULT,
        help_text="Read-aloud style: speed and pitch of the browser voice.",
    )
    time_zone = models.CharField(
        max_length=64,
        default="Asia/Dhaka",
        help_text="IANA time zone used for times the assistant says and schedules.",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "user"], name="uniq_persona_user"),
        ]


class AgentRun(WorkspaceScopedModel):
    """One agent turn: a user message, the model steps and tool calls, and the reply."""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        COMPLETE = "complete", "Complete"
        WAITING = "waiting", "Waiting for approval"
        STOPPED = "stopped", "Stopped by a limit"
        ERROR = "error", "Error"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    conversation = models.ForeignKey(
        "conversations.Conversation", on_delete=models.CASCADE, related_name="runs"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    steps = models.PositiveSmallIntegerField(default=0)
    cost_micros = models.PositiveBigIntegerField(default=0)
    tokens = models.PositiveBigIntegerField(default=0)
    log = models.JSONField(default=list, help_text="Tool calls and results, for the UI.")
    stop_reason = models.CharField(max_length=200, blank=True)
    skill_name = models.CharField(max_length=60, blank=True, help_text="Skill used, if any.")


class Approval(WorkspaceScopedModel):
    """A tool call that writes, sends, spends or touches a device. Runs only when approved."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        EXECUTED = "executed", "Approved and done"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Approved but failed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    run = models.ForeignKey(
        AgentRun, null=True, blank=True, on_delete=models.SET_NULL, related_name="approvals"
    )
    tool = models.CharField(max_length=64)
    risk = models.CharField(max_length=16)
    summary = models.CharField(max_length=300)
    arguments = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    result = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "user", "status"])]
