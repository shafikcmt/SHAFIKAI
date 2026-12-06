"""Transactional email bodies. Plain text, brand from settings, no secrets or tracking."""

from __future__ import annotations

from django.conf import settings


def _money(minor: int, currency: str) -> str:
    symbol = {"BDT": "৳", "USD": "$"}.get(currency, currency + " ")
    return f"{symbol}{minor / 100:.2f}"


def welcome(user) -> tuple[str, str]:
    brand = settings.APP_BRAND_NAME
    name = user.first_name or "there"
    return (
        f"Welcome to {brand}",
        f"Hi {name},\n\nYour {brand} account is ready. Open {settings.WEB_ORIGIN}/dashboard to start "
        f"chatting with your agent.\n\nIf you did not sign up, you can ignore this email.\n",
    )


def receipt(payment) -> tuple[str, str]:
    brand = settings.APP_BRAND_NAME
    return (
        f"Your {brand} receipt",
        f"Thanks for your payment.\n\nPlan: {payment.plan.name}\n"
        f"Amount: {_money(payment.amount_minor, payment.currency)}\n"
        f"Reference: {payment.provider_payment_id}\nDate: {payment.created_at:%Y-%m-%d}\n",
    )


def digest(persona, content: str) -> tuple[str, str]:
    return (
        f"Your daily digest from {persona.name}",
        content + "\n\nTurn this off in Agent settings.\n",
    )
