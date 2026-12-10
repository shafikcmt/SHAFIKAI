import uuid

from django.conf import settings
from django.db import models

from workspaces.models import Workspace, WorkspaceScopedModel


class Plan(models.Model):
    """Usage limits and entitlements per plan. Prices and subscriptions live in `billing`.

    A limit of 0 means "no platform-paid usage allowed". Limits count only calls that run on the
    platform's own key; BYOK calls are recorded but do not use the plan allowance.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=60)
    daily_token_limit = models.PositiveBigIntegerField(default=0)
    monthly_token_limit = models.PositiveBigIntegerField(default=0)
    default_model = models.ForeignKey(
        "ai_gateway.AIModel", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    max_skills = models.PositiveIntegerField(default=3, help_text="Custom skills per workspace.")
    max_documents = models.PositiveIntegerField(
        default=5, help_text="Knowledge documents per workspace."
    )
    # Entitlements enforced by later modules (G1 mail, M5 voice); stored here so plans are complete.
    max_mailboxes = models.PositiveIntegerField(default=1)
    monthly_voice_minutes = models.PositiveIntegerField(default=0)
    max_devices = models.PositiveIntegerField(
        default=1, help_text="Desktop devices each person can sign in per workspace."
    )
    monthly_ai_drafts = models.PositiveIntegerField(default=0, help_text="AI mail drafts.")
    monthly_mail_summaries = models.PositiveIntegerField(default=0, help_text="AI inbox summaries.")
    is_public = models.BooleanField(
        default=False, help_text="Shown on the plans page (only with an active price)."
    )
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_default = models.BooleanField(
        default=False, help_text="Plan used by workspaces without an assigned plan."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class WorkspacePlan(models.Model):
    """Which plan a workspace is on. M4 billing updates this from subscriptions."""

    workspace = models.OneToOneField(
        Workspace, primary_key=True, on_delete=models.CASCADE, related_name="plan_link"
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.workspace} → {self.plan}"


class KeySource(models.TextChoices):
    PLATFORM = "platform", "Platform key"
    BYOK = "byok", "Workspace key (BYOK)"


class UsageReservation(WorkspaceScopedModel):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        SETTLED = "settled", "Settled"
        RELEASED = "released", "Released"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    model_key = models.CharField(max_length=64)
    key_source = models.CharField(max_length=16, choices=KeySource.choices)
    reserved_tokens = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    expires_at = models.DateTimeField()


class UsageEvent(WorkspaceScopedModel):
    """One AI call. Written after every call, success or failure (CLAUDE.md rule 6)."""

    class Outcome(models.TextChoices):
        OK = "ok", "OK"
        ERROR = "error", "Error"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    reservation = models.OneToOneField(
        UsageReservation, null=True, on_delete=models.SET_NULL, related_name="event"
    )
    purpose = models.CharField(max_length=32, default="chat")
    provider = models.CharField(max_length=32)
    model_key = models.CharField(max_length=64)
    provider_model = models.CharField(max_length=120)
    key_source = models.CharField(max_length=16, choices=KeySource.choices)
    input_tokens = models.PositiveBigIntegerField(default=0)
    output_tokens = models.PositiveBigIntegerField(default=0)
    cost_micros = models.PositiveBigIntegerField(default=0, help_text="Micro-USD (integer).")
    outcome = models.CharField(max_length=16, choices=Outcome.choices, default=Outcome.OK)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens
