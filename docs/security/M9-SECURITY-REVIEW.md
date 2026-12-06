# M9 security review (branch `claude/blissful-goodall-7lquun`, base `1c56745`)

**Scope:** whole repository (API, web, desktop core + shell, CI, docs). **Method:** manual code review by the
implementing agent (not independent), automated sweeps added as tests, `bandit`, `pip-audit`, `npm audit`,
`cargo audit`, load/concurrency tests. **This is a self-review: it is not a substitute for an independent
penetration test (release gate G18 stays FAIL).** Severity is reported as found; nothing is downgraded.

## Findings

| ID | Sev | Finding | Status | Evidence |
|---|---|---|---|---|
| S01 | **High** | `X-Forwarded-For` was honoured by DRF (`NUM_PROXIES` unset) → login/signup/password-reset throttles bypassable by sending a different header per request; audit IP could be forged. | **Fixed** — `TRUSTED_PROXY_COUNT` (prod requires it explicitly), shared `core.ip.client_ip` | `tests/test_hardening.py::test_client_ip_*`, `::test_login_throttle_cannot_be_bypassed_by_spoofing_xff` |
| S02 | **High** | Daily **message limit could be exceeded under concurrency**: in-flight reservations counted toward tokens but not messages (120 parallel requests, limit 30 → **35** succeeded). Found by `tools/loadtest/limit_race.py`. Same class of bug in **voice minutes** (no hold was taken before the provider call). | **Fixed** — held reservations count against messages; voice takes a durable hold converted in place | race tool now 30/30 ×3 runs; `test_in_flight_messages_*`, `test_in_flight_voice_seconds_*` |
| S03 | Medium | No per-account login lockout (distributed credential stuffing of one account). | **Fixed** — 10 failures/15 min per account → 429, even for the right password while locked | `test_account_lockout_*`, `test_success_resets_failure_counter` |
| S04 | Medium | Django admin login (`/admin/login`) had no throttle (DRF throttles don't cover it). | **Fixed** — per-IP limiter middleware (10/min). Still recommend network-restricting `/admin/` | `test_admin_login_is_rate_limited` |
| S05 | Medium | A verified `payment.succeeded` event granted the plan without checking amount/currency against the plan price. | **Fixed** — below-price or unknown-currency events are ignored and audited | `test_paid_event_below_plan_price_never_grants_access` |
| S06 | Medium | Web app sent no security headers. | **Fixed (baseline)** — frame-ancestors/XFO, nosniff, referrer, permissions-policy (mic self only), HSTS, base-uri/form-action/object-src. **Not** a script-src CSP (see R1). | `curl -I` output verified locally |
| S07 | Medium | Prod settings accepted unsafe config: `WEB_ORIGIN` defaulted to localhost, non-Fernet `FIELD_ENCRYPTION_KEY` failed late, weak/dev `SECRET_KEY`, wildcard hosts, http origins. | **Fixed** — fail-closed validation at startup | `tests/test_prod_settings.py` (13 cases) |
| S08 | Medium | Password-reset email was sent synchronously: timing oracle for account existence and a 500 on SMTP outage. | **Fixed** — queued via Celery on commit; token generated in the worker (never on the broker) | `test_password_reset_flow_and_no_enumeration` |
| S09 | Medium | Desktop device tokens never expired. | **Fixed** — 60-day sliding idle expiry (revocation already immediate) | `test_idle_device_token_expires_*` |
| S10 | Low | Mock billing provider accepted an empty webhook secret (dev/test only; refused in prod). | **Fixed** | — |
| S11 | Low | Verified webhook with a non-UUID `workspace_id` → 500. | **Fixed** (ignored + recorded) | `test_webhook_with_non_uuid_workspace_*` |
| S12 | Low | MD5 in SSLCOMMERZ `verify_sign` (bandit B324 *High*). Mandated by the provider; success events are additionally confirmed server-to-server (`val_id` validation). | **Accepted**, flagged `usedforsecurity=False`, documented | `bandit -ll` clean |

## Verified-by-test properties (no finding)
- **Tenant isolation:** `tests/test_security_sweep.py` enumerates **every routed `/api/` URL** and (a) calls it anonymously (must be 401/403/404/405 unless in the public allow-list) and (b) calls every `<ws>`/`<pk>` route as a logged-in *other* tenant with all HTTP verbs (>100 probes; must be 404/405, never 200/403/500). New routes are covered automatically; the public allow-list is asserted not to go stale.
- **BYOK secrets:** Fernet-encrypted at rest, never returned (`last4` only), audit metadata redacted by key name, admin-only management, no silent fallback from BYOK to platform key (rule 7, existing tests).
- **Licensing:** PKCE S256, loopback-only redirect (8 hostile URIs tested), single-use 2-min codes burned on any attempt, hashed token storage, device limit enforced under a row lock, immediate revoke, role-removal invalidates the device.
- **Agent permissions:** every non-read tool needs approval (`test_tool_risk_policy_*`); device actions are allow-listed in 3 places and can only be approved on the registered PC (409 from web); Telegram/web cannot approve them.
- **Usage/billing enforcement:** limits are checked before the call and settled after; webhook idempotency tables; sandbox-only billing (`live` refused at startup).

## Remaining risks (open — read before any wider release)
| ID | Sev | Risk |
|---|---|---|
| R1 | Medium | No strict `script-src` CSP (needs per-request nonces via `proxy.ts`). XSS defence relies on sanitized Markdown (tested) and React escaping. |
| R2 | **Medium-High for public** | **No email verification.** Anyone can register someone else's address (squatting / free-trial farming; the victim then can't sign up). Must be fixed before public beta. **M9.1: mitigated for private beta only** (invite bound to one email, single-use, server-enforced) — NOT fixed. |
| R3 | Medium | BYOK uses a single Fernet key; no rotation (`MultiFernet`) and losing the key makes every stored BYOK key unrecoverable (back it up separately — see runbook). |
| R4 | Medium | Django admin has password-only auth (no MFA). Restrict by network/VPN and use a long unique password. |
| R5 | Medium | Prompt injection through web-search/memory content can *propose* actions; mitigated by approval gates but a user can be socially engineered into approving. |
| R6 | Medium | Real provider behaviour never exercised: Paddle/SSLCOMMERZ sandbox webhooks (the new amount check assumes minor units match `Plan.price_*_minor`), LiteLLM/OpenAI, Telegram, SMTP. |
| R7 | Low-Medium | Signup reveals whether an email exists (usability trade-off; throttled). Trial abuse via many signups. |
| R8 | Low | Concurrent SSE streams per user are not capped (worker exhaustion by one user is plan-limited but not rate-limited per stream). |
| R9 | Low | Audit log is not tamper-evident and has no retention policy; no account-deletion/data-export flow (privacy obligations before public launch). |
| R10 | Low | Rust: 4 "unmaintained" advisories (`chrono`, `zbus_names`, `zvariant`, `zvariant_derive`) via Tauri/keyring on **Linux** only; no known vulnerabilities (cargo audit). |
| R11 | Info | No security monitoring/alerting or error tracking is wired up. **M9.1: code in place** (Sentry opt-in + scrubber, `/api/health/` db/redis/migrations/worker, uptime workflow) but **not verified against a real Sentry project or the live uptime workflow** (schedules only run from the default branch after merge). |

## M9.1 status update (private beta)

Findings S01–S12 keep their M9 status. No finding was downgraded. New items found while doing M9.1:

| ID | Sev | Finding | Status | Evidence |
|---|---|---|---|---|
| S13 | High (for private beta) | Registration was open to anyone. | **Fixed** — `REGISTRATION_MODE=invite` is the default and the only value prod accepts; invites are hashed, email-bound, single-use, expiring, revocable; error never reveals which emails are invited. | `tests/test_invites.py` (9), `tests/test_prod_settings.py`, invite e2e (local) |
| S14 | Medium | Email rows stuck in `sending` (worker crash mid-send) were never retried. | **Fixed** — rows stuck > 10 min are retried. | `tests/test_smtp.py` |
| S15 | Medium | `/api/health/` returned OK with pending migrations; unhandled 500s were not logged. | **Fixed** — health reports `migrations`, optional `worker`; errors logged to stderr. | `tests/test_health.py`, `tests/test_observability.py` |
| S16 | Low | Web `typecheck` depended on locally generated Next route types (CI failed on a clean checkout). | **Fixed** — `next typegen` runs first. | CI web job |

Still open after M9.1: R1, R3–R10 unchanged; R6 (real provider behaviour) is **still unverified** — no real LLM, SMTP, Paddle/SSLCOMMERZ or Telegram call has been made. G18 (independent pen test) remains FAIL.
