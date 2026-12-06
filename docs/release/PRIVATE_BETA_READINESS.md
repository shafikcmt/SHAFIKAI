# Private Beta Readiness (M9.1)

Branch `claude/blissful-goodall-7lquun` · PR #1 (draft, **not merged**) · Baseline HEAD `ae59df2`.
Kept: `BILLING_MODE=disabled`, public registration disabled, desktop distribution disabled, no public deployment.

## Decision: **NO-GO for inviting external users today. Conditional GO** once the six conditions at the bottom are
done on the real staging host and recorded here. The code and tooling are ready; the *real-world verification*
(real LLM, real SMTP, staging TLS/proxy/admin, off-host backup, staging restore) has **not** been performed, because
this session had no provider/SMTP credentials, no network route to those services, and no staging host. Nothing
below is marked complete without evidence.

## Status of the nine priorities
| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Full GitHub Actions CI on a PR | **DONE** | Run `47611687108` on `8f2e962`: api, web, desktop-core, security, e2e all **success**. See "CI evidence" |
| 2 | Invite-only registration, server-enforced | **DONE** | 9 pytest tests, prod refuses `REGISTRATION_MODE!=invite`, local browser e2e, prod-like nginx rehearsal (uninvited signup → 403) |
| 3 | Error tracking, health, uptime alerts | **PARTIAL** | Code + tests done. **Not verified**: delivery to a real Sentry project; the uptime workflow (`.github/workflows/uptime.yml`) only runs from the default branch after merge and needs repo variable `UPTIME_API_URL` |
| 4 | One real LLM provider | **NOT VERIFIED** | Operator command `manage.py verify_live_llm` written and unit-tested with a stub; **never run against a real provider** (owner declined to supply a key; Anthropic hosts not permitted for credential entry; api.openai.com unreachable from the sandbox) |
| 5 | SMTP delivery + failure handling | **PARTIAL** | Failure handling verified at protocol level against a local SMTP server (6 tests). **Real delivery not verified**; operator command `manage.py send_test_email <addr>` ready |
| 6 | Prod config, TLS, TRUSTED_PROXY_COUNT, admin restriction | **PARTIAL** | `tools/ops/check_prod_config.py` passed 12/12 against a *local* nginx with a self-signed cert. **Not the staging host**: real certificate, real proxy count and admin allow-list unverified |
| 7 | Off-host PostgreSQL backups + recovery doc | **PARTIAL** | Encrypted backup/restore tooling, timer, runbook done and drilled locally. **No real off-host upload target tested** |
| 8 | Restore on staging + BYOK recovery with separate key | **NOT DONE** | Local drill only (below). No staging host available |
| 9 | M9 findings reviewed/updated | **DONE** | `docs/security/M9-SECURITY-REVIEW.md` ("M9.1 status update"); no finding downgraded |

## CI evidence
PR: https://github.com/shafikcmt/SHAFIKAI/pull/1 (draft).
| Run | Commit | Result | Notes |
|---|---|---|---|
| 47610938217 | `ca3f8a6` | **failure** | `web` typecheck: `LayoutProps` missing on a clean checkout (types were only generated locally). e2e skipped |
| 47611022071 | `2fd4df6` | **failure** | same |
| 47611368334 | `b771bb7` | **failure** | typecheck fixed (`next typegen`); `desktop-core` failed: `loopback::tests::returns_code_and_ignores_stray_requests_first` — *Connection reset by peer* |
| 47611687108 | `8f2e962` | **success** | all five jobs green |

The third failure was a **real bug, not test noise**: the loopback listener closed the socket with unread request
bytes, so the kernel could send RST and the browser would see a reset instead of the "Signed in" page. Fixed (read the
full request head, shutdown + drain before close); 30 consecutive local `cargo test` runs passed afterwards. The
Windows desktop app itself was never built or run (no Windows host).

## Local test commands and results (this container, final state)
| Command | Result |
|---|---|
| `cd apps/api && pytest` | **226 passed** (run before the final docs/Rust commits; no API code changed since) |
| `cd apps/api && ruff check .` | All checks passed |
| `cd apps/api && DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py makemigrations --check --dry-run` | No changes detected |
| `cd apps/web && npm run lint && npm run typecheck && npm test` | lint clean, typecheck clean (from clean `.next`), Vitest **32 passed** (9 files) |
| `cd apps/desktop/core && cargo test` | 15 passed (×30 repeated runs, 0 failures) |
| Invite-mode Playwright (`apps/web/e2e/invite.spec.ts`, local invite-mode API) | 1 passed |
| Playwright full suite | green in CI (run 47611687108, `e2e` job) |

## Provider and SMTP verification
- **LLM:** not verified live. To do on staging: `AI_ALLOW_LIVE_CALLS=true VERIFY_LLM_API_KEY=<low-limit test key> python manage.py verify_live_llm --model openai-mini` — one ≤5-token completion plus one streamed call; prints latency/tokens, never the key; fails if token usage is missing (metering would be wrong). Paste the output here.
- **SMTP, verified locally (protocol level, `aiosmtpd`):** delivery; idempotent (no duplicate on retry); recipient rejected → later retry delivers exactly once; server down → row stays retryable, signup unaffected; rows stuck in `sending` >10 min are recovered (bug found and fixed, S14).
- **SMTP, real:** not verified. To do: `python manage.py send_test_email you@yourdomain` against the real provider, confirm inbox (not spam), check SPF/DKIM/DMARC.

## Production configuration / TLS / proxy / admin
Local rehearsal only (prod settings under gunicorn behind local nginx with a self-signed cert, `TRUSTED_PROXY_COUNT=1`): 12/12 checks — settings load, TLS, health, HSTS, nosniff/XFO, http→https redirect, registration mode, uninvited signup 403, `/admin/` blocked, dev endpoint 404, spoofed `X-Forwarded-For` does not evade the login throttle, web security headers. The probe also correctly **failed** when I simulated a wrong proxy count, so it detects misconfiguration. Run on staging:
```bash
python tools/ops/check_prod_config.py --api-url https://<staging-api> --web-url https://<staging-web> --http-url http://<staging-api> --expect-admin-blocked --probe-throttle
```

## Backup / restore evidence (local drill only)
Encrypted (`age`) backup of a 39-table, 1.8 MB DB; simulated upload to a local directory; restore-verify **PASS**: checksum, per-table row counts, no pending migrations, `verify_byok ok=1 failed=0`. Negative cases all fail as required: wrong `FIELD_ENCRYPTION_KEY`, tampered file, wrong age identity. Details: `docs/ops/BACKUP_RESTORE.md`. **Not done:** real off-host upload, restore on the staging host, realistic-size RTO/RPO, WAL/PITR, retention.

## Remaining security risks
See `docs/security/M9-SECURITY-REVIEW.md`. Most relevant to a private beta: R2 no email verification (mitigated only by invite-only), R3 single BYOK key with no rotation (key loss = all BYOK keys lost), R4 admin password-only (restrict by network), R5 prompt injection can *propose* actions (approval gates mitigate), R6 real provider behaviour unexercised (LLM/SMTP/Paddle/SSLCOMMERZ/Telegram), R9 no data export/deletion flow, R1 no strict script-src CSP. G18 independent penetration test: **FAIL/not done**. The security review is a self-review.

## Conditions to flip to GO (owner, on staging; record output in this file)
1. Deploy via GitHub Actions only; run `check_prod_config.py` (command above) — all checks pass with the real certificate and the real `TRUSTED_PROXY_COUNT`.
2. Run `verify_live_llm` with a low-limit test key — PASS.
3. Run `send_test_email` to a real inbox; verify SPF/DKIM/DMARC.
4. Set `SENTRY_DSN`; trigger a test error and confirm it arrives scrubbed. Set repo variable `UPTIME_API_URL`; after the owner-approved merge, confirm the uptime workflow runs and opens/closes an incident.
5. Run `pg_backup.sh` with a real `BACKUP_UPLOAD_CMD`, enable the systemd timer and a dead-man's-switch; store the age identity and `FIELD_ENCRYPTION_KEY` outside the DB host.
6. Run `pg_restore_verify.sh` on the staging host from the off-host copy with the separately stored `FIELD_ENCRYPTION_KEY` — PASS including `verify_byok`.
