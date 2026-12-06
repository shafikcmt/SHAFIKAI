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
python tools/ops/check_prod_config.py --api https://<staging-api> --web https://<staging-web> --http-url http://<staging-api> --expect-admin-blocked --probe-throttle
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

---
# M9.2 — Staging verification (HEAD `186dbdf`, CI green on that commit: run 47612037380)

**Result: 0 of 6 conditions verified. Recommendation: NO-GO (unchanged).** M9.2 needs things this session does not have, so nothing was run and nothing is marked passed.

## What was checked in this session (2026-12-06)
| Check | Result |
|---|---|
| Provider/SMTP/Sentry/backup credentials present in the session environment (names only, values never printed) | None (only the platform's own `ANTHROPIC_BASE_URL` proxy variable, which is not a test key and is not used) |
| Staging host / computer attached (`list_computer_folders`) | None: `folders: []` |
| Repository variables / environments (`UPTIME_API_URL`, staging environment) | Not readable: the GitHub proxy returns 403 for Actions variables and environments |
| Outbound path to the real Anthropic API with a test key | `request_credential` is refused for Anthropic hosts in this environment, so no key can be provided here |

## The six conditions
| # | Condition | Status | Blocker |
|---|---|---|---|
| 1 | Real Anthropic inference (`verify_live_llm --model claude-fast`) | **NOT VERIFIED** | no usable test key path in this environment |
| 2 | Real SMTP delivery (`send_test_email`) | **NOT VERIFIED** | no SMTP credentials/network route |
| 3 | Staging TLS, proxy count, admin restriction (`check_prod_config.py`) | **NOT VERIFIED** | no staging host (local rehearsal 12/12 is not a substitute) |
| 4 | Off-host encrypted backup + restore | **NOT VERIFIED** | no off-host target |
| 5 | Sentry delivery + uptime alert | **NOT VERIFIED** | no DSN; uptime workflow runs only on the default branch after an approved merge and needs `UPTIME_API_URL` |
| 6 | Staging restore with the separately stored `FIELD_ENCRYPTION_KEY` | **NOT VERIFIED** | no staging host; key custody is outside this session by design |

## How to complete it (run on the staging host or an operator machine; paste redacted output under each heading)
Never paste keys, DSNs, passwords or age identities. Run these with values supplied through the host's secret store.

1. **LLM:** `AI_ALLOW_LIVE_CALLS=true VERIFY_LLM_API_KEY=… python manage.py verify_live_llm --model claude-fast` — expect `LIVE PROVIDER CHECK: PASS` with non-zero input/output tokens.
2. **SMTP:** `python manage.py send_test_email <inbox you control>` — expect `SMTP CHECK: PASS`, then confirm inbox placement and SPF/DKIM/DMARC. Also trigger a password reset for an invited test user.
3. **Prod config:** `python tools/ops/check_prod_config.py --api https://<api> --web https://<web> --http-url http://<api> --expect-admin-blocked --probe-throttle` — all checks must pass with the real certificate and real `TRUSTED_PROXY_COUNT`; confirm `/admin/` is unreachable from a non-allow-listed network.
4. **Backup:** `tools/ops/pg_backup.sh` with the real `BACKUP_UPLOAD_CMD`; confirm the object exists off-host; enable `shafik-backup.timer` and a dead-man's-switch.
5. **Sentry/uptime:** set `SENTRY_DSN`, raise a deliberate test error, confirm the event arrives with no body/cookie/header/user data; set repo variable `UPTIME_API_URL`, and after the owner-approved merge confirm the uptime workflow opens and closes an `incident` issue (stop the API briefly to prove it).
6. **Restore:** on the staging host, from the off-host copy, `tools/ops/pg_restore_verify.sh` with the age identity and the separately stored `FIELD_ENCRYPTION_KEY` — expect checksum, row counts, migrations and `verify_byok failed=0`.

Constraints held: `BILLING_MODE=disabled`, invite-only registration, no public signup, no desktop distribution, no merge, no deployment; PR #1 remains a draft.

## GO/NO-GO for an invited web-only private beta
**NO-GO.** Flip to GO only when all six rows above read VERIFIED with redacted output recorded here.

---
# M9.3 — Staging preparation (no verification performed)
Added, still **NO-GO** and all six conditions **NOT VERIFIED**:
- `docs/release/STAGING_VERIFICATION_RUNBOOK.md` — per condition: objective, env/credentials, exact commands, expected result, failure indicators, evidence to capture, precautions/redaction, rollback.
- `docs/release/STAGING_EVIDENCE_LOG.md` — six rows, all NOT VERIFIED; the only place a row may become PASS (with an evidence reference).
- `tools/ops/staging_preflight.py` — **configuration-only** preflight (no network, never prints secrets); a pass is not evidence.
- Hardening found while writing the runbook: `pg_restore_verify.sh` now refuses to drop the database named in `DATABASE_URL` or an unsafe target name, and requires at least one decryptable BYOK key (`verify_byok --min`, default `BYOK_MIN=1`) so a restore of an empty credentials table can no longer "pass" the BYOK check vacuously. Corrected the documented `check_prod_config.py` flags (`--api`/`--web`) and the `BACKUP_UPLOAD_CMD` placeholder (`{file}`).
- Found by re-running the local drill: `pg_restore_verify.sh` connected to PostgreSQL through ambient `PG*` variables instead of `DATABASE_URL` (failed with `role "root" does not exist` on a host without them). It now uses the server part of `DATABASE_URL` for every connection. Local re-drill after the change (**local, not staging, not evidence for condition 4/6**): fresh encrypted backup → restore PASS (`byok_credentials ok=1 failed=0`); wrong key → FAIL (`ok=0 failed=1`), exit 1. A backup that predated a migration was correctly rejected (`migrations pending`).
- Local test results for this change set: API pytest **241 passed**, ruff clean, `makemigrations --check` clean, bandit `-ll` clean, web lint/typecheck clean + Vitest 32 passed, `cargo test` 15 passed. Playwright e2e is run by CI (the `e2e` job), not re-run locally for this docs/tooling-only change.
