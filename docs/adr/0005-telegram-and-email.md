# 0005 — Telegram and transactional email

Status: accepted (M6)

## Telegram
- **Linking.** A workspace owner/admin generates an 8-character one-time code (unambiguous alphabet, 10-minute TTL). Only an HMAC of the code is stored. The user sends `/link CODE` (or follows the `t.me/<bot>?start=CODE` deep link). Codes are single-use; redemption is attempt-limited (5 per Telegram user per 10 minutes) and a Telegram account can be linked to one workspace only.
- **Webhook.** `POST /api/channels/telegram/webhook/` is session/CSRF-free and authenticated only by the `X-Telegram-Bot-Api-Secret-Token` header (constant-time compare). It fails closed: disabled mode or an unset secret returns 404, a wrong secret 403.
- **Idempotency.** `TelegramUpdate.update_id` is the primary key; a re-delivered update returns `{duplicate: true}` and does nothing. If processing crashes, the update is marked `failed` and we still answer 200: Telegram's retry would be ignored anyway, and a retry could double-send replies or double-charge usage.
- **Same agent, same limits.** Messages go through `agents.services.run_agent` exactly as in the web app, so plan limits, usage events, model routing and the tool-risk policy all apply. Approvals are **never** granted from Telegram: the bot tells the user to approve in the app. Only private chats are handled; groups, bots, edits and non-text updates are ignored. Viewer-role members cannot chat.
- **Modes.** `TELEGRAM_MODE` = `disabled` (default) | `mock` (dev/tests: replies go to an in-memory outbox) | `live` (needs bot token + secret). Production refuses `mock`. `manage.py telegram_set_webhook <https-url>` registers the webhook with the secret; it should run from the deploy workflow, not by hand.

## Email
- Plain-text transactional mail through Django's email backend. Resend works over SMTP (`EMAIL_HOST=smtp.resend.com`, user `resend`, password = API key); any SMTP provider works. Production refuses the console backend.
- Sent from Celery tasks (`send_welcome_email`, `send_receipt_email`, digest delivery) with retries. `EmailLog.idempotency_key` makes each send at-most-once; a *failed* send may be retried. Signup and receipt emails are queued on commit, so a rolled-back transaction never emails.
- The daily digest is emailed to the workspace owner and sent to linked Telegram chats, only when the digest toggle is on.

## Not verified
- Nothing has run against the real Telegram Bot API or a real SMTP/Resend account (no credentials or network here). The Telegram client and `setWebhook` call are unit-tested with mocked HTTP.
- Bangla/Unicode rendering in real email clients is untested.
- No delivery tracking (bounces/complaints) yet.
