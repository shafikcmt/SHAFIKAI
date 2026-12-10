"""Subscriptions, payments, webhook log and the credit ledger.

Money is stored as integer minor units (paisa, cents) with an ISO currency code (CLAUDE.md
rule 10). Payments and ledger entries are append-only records of what happened.
"""

import uuid

from django.conf import settings
from django.db import models

from workspaces.models import WorkspaceScopedModel, WorkspaceScopedQuerySet


class Currency(models.TextChoices):
    BDT = "BDT", "Taka (BDT)"
    USD = "USD", "US dollar (USD)"


class Provider(models.TextChoices):
    SSLCOMMERZ = "sslcommerz", "SSLCOMMERZ (bKash, Nagad, cards in BDT)"
    PADDLE = "paddle", "Paddle (cards in USD)"


class PlanPrice(models.Model):
    """A monthly price for a plan, in one currency, through one provider. Set by the admin."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey("usage.Plan", on_delete=models.CASCADE, related_name="prices")
    currency = models.CharField(max_length=3, choices=Currency.choices)
    provider = models.CharField(max_length=16, choices=Provider.choices)
    amount_minor = models.PositiveIntegerField(help_text="Per month, in paisa or cents.")
    provider_price_id = models.CharField(
        max_length=64, blank=True, help_text="Paddle price id (pri_…). Not used by SSLCOMMERZ."
    )
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "currency", "provider"],
                condition=models.Q(active=True),
                name="uniq_active_plan_price",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_minor__gt=0), name="plan_price_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.plan} {self.amount_minor / 100:.2f} {self.currency}/month"


class Subscription(WorkspaceScopedModel):
    """The workspace's paid plan. One per workspace; Free needs no subscription."""

    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Payment due (grace period)"
        CANCELED = "canceled", "Canceled"

    plan = models.ForeignKey("usage.Plan", on_delete=models.PROTECT, related_name="+")
    price = models.ForeignKey(PlanPrice, null=True, on_delete=models.SET_NULL, related_name="+")
    provider = models.CharField(max_length=16, choices=Provider.choices)
    provider_subscription_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices)
    current_period_end = models.DateTimeField(null=True, blank=True)
    grace_until = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace"], name="uniq_subscription_workspace"),
        ]


class Payment(WorkspaceScopedModel):
    """One checkout attempt and its outcome. `tran_id` is our idempotency key with providers."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for payment"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELED = "canceled", "Canceled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    price = models.ForeignKey(PlanPrice, on_delete=models.PROTECT, related_name="+")
    provider = models.CharField(max_length=16, choices=Provider.choices)
    tran_id = models.CharField(max_length=64, unique=True)
    provider_ref = models.CharField(max_length=128, blank=True)
    amount_minor = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, choices=Currency.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class WebhookEvent(models.Model):
    """Every provider event we accepted, keyed by the provider's event id (replay protection)."""

    id = models.BigAutoField(primary_key=True)
    provider = models.CharField(max_length=16, choices=Provider.choices)
    event_id = models.CharField(max_length=128)
    event_type = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)
    result = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "event_id"], name="uniq_webhook_event"),
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.event_type} {self.event_id}"


class LedgerEntryQuerySet(WorkspaceScopedQuerySet):
    def update(self, **kwargs):
        raise TypeError("Credit ledger entries are append-only.")

    def delete(self):
        raise TypeError("Credit ledger entries are append-only.")


class CreditEntry(WorkspaceScopedModel):
    """Append-only credit ledger. `balance_after` can never go below zero (DB constraint)."""

    delta = models.BigIntegerField()
    balance_after = models.BigIntegerField()
    reason = models.CharField(max_length=120)
    reference = models.CharField(max_length=128, unique=True, help_text="Idempotency key.")

    objects = LedgerEntryQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(balance_after__gte=0), name="credit_balance_not_negative"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("Credit ledger entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Credit ledger entries are append-only.")
