# 0003 — Billing (sandbox only)

Status: accepted (M4)

## Decisions
- **Mode guard.** `BILLING_MODE` accepts only `disabled` (default) or `sandbox`; any other value, including `live`, makes settings fail to import. Going live is a code change that needs the owner's approval. `BILLING_MOCK_PROVIDER` (dev/test) is refused in production settings.
- **DB-driven plans.** `billing.Plan` holds prices (integer minor units, BDT poisha / USD cents) and entitlements. Usage limits read these rows (editable in the Django admin); `settings.PLAN_LIMITS` is only a fallback.
- **Provider interface.** `create_checkout` + `parse_webhook`. Adapters: SSLCOMMERZ (BDT), Paddle (USD), and a mock that uses Paddle's signature scheme. Currency picks the provider.
- **Webhooks** are unauthenticated and CSRF-exempt but must pass: signature check, timestamp window (Paddle/mock, 5 min), and for SSLCOMMERZ a server-to-server validation call (its IPN has no timestamp). `WebhookEvent(provider, event_id)` is unique, so a replayed or duplicated delivery returns `duplicate` and changes nothing. Payments are unique on `(provider, provider_payment_id)`.
- **States.** `trial -> active -> past_due (grace 3 days) -> canceled`. Access follows `grants_access`; `sweep` (hourly Celery beat) expires trials, ends grace periods and finishes period-end cancellations. A successful payment from `past_due` returns to `active`.
- **Credit ledger.** Append-only entries (`save` on an existing row and `delete` raise), idempotent by key, with a cached balance protected by a DB `CHECK (balance >= 0)` and a row lock, so it cannot go negative even if code bypasses the service.

## Not yet verified
- The SSLCOMMERZ and Paddle adapters are unit-tested against locally computed signatures and mocked HTTP only. They have **not** been run against the providers' sandboxes (no credentials/network here). Signature formats follow the providers' public docs and must be confirmed in sandbox before any live use.
- Credits are granted per payment but not yet spent by any feature.
