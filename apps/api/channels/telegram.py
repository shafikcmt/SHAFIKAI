"""Telegram Bot API client. `mock` mode records messages in OUTBOX instead of calling Telegram."""

from __future__ import annotations

import requests
from django.conf import settings

API = "https://api.telegram.org"
MAX_LEN = 4096  # Telegram's per-message limit

OUTBOX: list[dict] = []  # mock mode only (tests/dev)


def _chunks(text: str) -> list[str]:
    return [text[i : i + MAX_LEN] for i in range(0, len(text), MAX_LEN)] or [""]


def send_message(chat_id: int, text: str) -> None:
    for part in _chunks(text):
        if settings.TELEGRAM_MODE == "mock":
            OUTBOX.append({"chat_id": chat_id, "text": part})
        elif settings.TELEGRAM_MODE == "live":
            resp = requests.post(
                f"{API}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": chat_id, "text": part},
                timeout=15,
            )
            resp.raise_for_status()
        else:
            raise RuntimeError("Telegram is disabled")


def set_webhook(url: str) -> dict:
    """Register our webhook with Telegram, including the secret it must echo back."""
    resp = requests.post(
        f"{API}/bot{settings.TELEGRAM_BOT_TOKEN}/setWebhook",
        json={
            "url": url,
            "secret_token": settings.TELEGRAM_WEBHOOK_SECRET,
            "allowed_updates": ["message"],
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()
