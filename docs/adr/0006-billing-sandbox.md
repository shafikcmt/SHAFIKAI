# ADR 0006: Billing (sandbox only)

- Status: Accepted (M4a)
- Date: 2026-12-10

## Decision
1. **Plans and prices are data.** `usage.Plan` holds limits and entitlements; `billing.PlanPrice`
   holds a monthly price per currency and provider, in integer minor units. Nothing is priced in
   code. A plan is for sale only when `is_public` and it has an active price. No paid plan or
   price is seeded: the owner sets them in admin.
2. **Two providers behind one interface** (`billing/providers`):
   - **SSLCOMMERZ** (BDT: bKash, Nagad, cards). It has no recurring billing in its standard API,
     so each payment buys 30 days. The browser return and the IPN are never trusted: each payment
     is confirmed server to server with the Order Validation API, and status, tran_id, amount,
     currency and risk level must all match our `Payment` row. Confirming is idempotent.
   - **Paddle Billing** (USD, merchant of record). We create a transaction with the workspace id
     in `custom_data` and redirect to Paddle's checkout. Paddle owns renewals and reports changes
     by webhook.
3. **Webhooks**: Paddle's `Paddle-Signature` (HMAC-SHA256 of `ts:raw body`) is checked, with a
   timestamp window (`PADDLE_WEBHOOK_TOLERANCE_SECONDS`, default 300 s to allow clock skew). Every
   accepted event id is stored once (`WebhookEvent`, unique per provider), so replays are
   answered but never applied twice. Handling and storing run in one transaction.
4. **Subscription states**: trial, active, past_due (grace, `BILLING_GRACE_DAYS`), canceled. The
   workspace keeps its paid plan through trial, active and past_due, then drops to the default
   plan. An hourly job moves expired prepaid months through grace to canceled.
5. **Credit ledger**: append-only (`save` on an existing row, `update` and `delete` raise), one
   entry per idempotency `reference`, written under a workspace row lock; a database check keeps
   `balance_after >= 0`.
6. **Sandbox only.** `BILLING_MODE` accepts `disabled` (default) or `sandbox`; `live` stops the
   app at start-up. Only sandbox endpoints are in the code. Going live needs the owner's OK and
   a new ADR.
7. Only workspace owners and admins can start a checkout or see payments.

## M4b
Staff-only platform overview (`/api/platform/overview/`, Admin page): 30-day counts, AI cost
and revenue per user. It reads counts and money only, never chats, notes, documents or mail,
answers 404 to non-staff, and every view is audited. Pricing method: `docs/COST_AND_PRICING.md`.
