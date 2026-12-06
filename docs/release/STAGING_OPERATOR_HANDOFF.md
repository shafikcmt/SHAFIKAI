# Staging operator handoff (M9.4)

For the authorized human operator. Read together with `STAGING_VERIFICATION_RUNBOOK.md` (full detail per
condition) and record results in `STAGING_EVIDENCE_LOG.md`.

**Status when handed over:** branch `claude/blissful-goodall-7lquun`, PR #1 draft/unmerged, CI green, release
decision **NO-GO**, all six conditions **NOT VERIFIED**. Nothing in this repository has been run against a real
service. Completing this handoff does not authorize a beta release; it produces the evidence for a new decision.

**Not authorized by this document:** production deployment, merging PR #1, enabling billing, opening public
registration, building or distributing desktop installers. Staging must be deployed only through GitHub Actions
(CLAUDE.md rule 12) and only with the owner's explicit authorization.

## 1. Required staging infrastructure
| Need | Notes |
|---|---|
| API host (Django/gunicorn + **Celery worker + beat**) and web host (Next.js) | Real DNS names and a **publicly trusted TLS certificate** on both. Worker *and* beat must run (heartbeat, emails, digests) |
| Reverse proxy in front of the API | Based on `infra/nginx/shafik.conf.example`: TLS, HSTS, `/admin/` allow-list, login rate limit, `X-Forwarded-For` overwritten with `$remote_addr`. Count the proxies: that number is `TRUSTED_PROXY_COUNT` |
| PostgreSQL 16 with `pgvector` + Redis | Staging data only. The restore server needs the `vector` extension and a role that may `CREATE DATABASE` |
| A network *outside* the admin allow-list, and one inside it | To prove `/admin/` is blocked and reachable respectively |
| Off-host backup target | Private bucket/remote in another failure domain, versioning + retention (e.g. 30 days), write-restricted credentials if possible |
| Dead-man's-switch monitor | e.g. healthchecks.io URL (`BACKUP_HEARTBEAT_URL`), plus an optional failure URL |
| Sentry project (staging) | DSN only; no PII features needed |
| GitHub repo access for the owner | To set the Actions variable `UPTIME_API_URL`; merging for condition 5b is the **owner's** decision |
| Operator machine | Python 3.12 + `pip install -r apps/api/requirements.txt -r apps/api/requirements-live.txt httpx`, `age`, `postgresql-client`, `jq`, `curl`, the provider CLI (e.g. `rclone`) |

## 2. Credentials and where they live
| Secret | Used by | Store | Must NOT be |
|---|---|---|---|
| Anthropic **test** key (dedicated, low spend limit) | condition 1 | Password manager → exported only into the shell for that command | in any env file kept on a server, git, CI, chat |
| SMTP user + password, sender domain | 2 | Staging secret store / `chmod 600` env file on the API host | in git/logs |
| `DJANGO_SECRET_KEY`, `DATABASE_URL`, `FIELD_ENCRYPTION_KEY` (app) | 3, 5 | Staging secret store (deploy-time injection) | in git; **`FIELD_ENCRYPTION_KEY` must also be held in a separate store, not on the DB host and not in the backup bucket** |
| `BACKUP_AGE_RECIPIENT` (public) + upload credentials | 4 | `/etc/shafik/backup.env` (0600, root:shafik) | the age **private** identity must not be here |
| age **private identity** | 6 | Password manager / second person | on the DB host, in the bucket, in git |
| `SENTRY_DSN` | 5 | Staging secret store | in git |
| Heartbeat URL | 4 | `backup.env` | public docs |

Keep secrets in an env file with mode 0600 outside the repository, and run `staging_preflight.py --env-file` against it.
Never paste a secret or an unredacted `DATABASE_URL` into chat, issues, PRs, docs or screenshots. Revoke/rotate the
test LLM key and SMTP test credentials after verification.

## 3. Order of execution
Run preflight (`python tools/ops/staging_preflight.py --env-file <file> --check <name>`) before each step. It validates
configuration only and always says so; it is **not** evidence.

1. **Condition 3 first (TLS / proxy / admin).** Everything else assumes a correct proxy count and TLS.
2. **Condition 2 (SMTP)** — needs the worker running; also exercises the reset flow with an invited test user.
3. **Condition 1 (Anthropic)** — one tiny call.
4. **Seed one dummy BYOK credential** on staging through the UI (so restore verification is not vacuous).
5. **Condition 4 (off-host backup)** — after the seed.
6. **Condition 6 (restore with the separately stored key)** — from the off-host copy, with the key/identity retrieved from their own stores.
7. **Condition 5 (Sentry + uptime)** — 5a (Sentry) any time; 5b (uptime workflow) only after the owner has approved a merge, since schedules run from the default branch.

## 4. Commands and expected results
| # | Command (details and variants in the runbook) | PASS looks like | FAIL looks like |
|---|---|---|---|
| 3 | `python tools/ops/check_prod_config.py --api https://<api> --web https://<web> --http-url http://<api> --env-file <staging.env> --expect-admin-blocked --probe-throttle` (from outside the allow-list) + `curl -sS -o /dev/null -w '%{http_code}\n' https://<api>/admin/login/` | every line `[PASS]`, exit 0; admin 403/404 from outside, loads from inside | any `[FAIL]`; untrusted/mismatched certificate; throttle-spoof check failing (= wrong `TRUSTED_PROXY_COUNT`); admin 200 from outside |
| 2 | `python manage.py send_test_email <inbox>`; password reset for an invited test user; repeat once with a wrong password | `SMTP CHECK: PASS`, mail in inbox (not spam), SPF/DKIM/DMARC pass, reset link works; wrong password → non-zero exit and the app keeps working | `SMTP send failed`, spam/missing mail, auth/DMARC fail |
| 1 | `AI_ALLOW_LIVE_CALLS=true VERIFY_LLM_API_KEY=… python manage.py verify_live_llm --model claude-fast` | `LIVE PROVIDER CHECK: PASS`, `in>0`, `usage_reported=True`, exit 0 | non-zero exit, auth error, model not found, no token usage. **Do not edit the model registry to force a pass — report the exact error** |
| 4 | `sudo systemctl start shafik-backup.service`; list the **off-host** target; confirm the object starts with the `age-encryption.org/v1` header; enable timer + heartbeat | `backup ok: …`, `.dump.age` + `.manifest.json` off-host, age header present, heartbeat received, missed-backup alert proven | `BACKUP FAILED`, missing/empty remote object, `PGDMP` magic (plaintext), no heartbeat |
| 6 | `tools/ops/pg_restore_verify.sh <name>.dump.age <name>.manifest.json restore_verify_<date>` (+ negative control with a different key) | `checksum ok`, `row counts match the manifest`, `migrations: none pending`, `byok_credentials ok≥1 failed=0`, `RESTORE VERIFY: PASS`; negative control exits ≠ 0 | checksum mismatch, row-count diff, pending migrations, `failed>0`/`ok=0`, refusal of the target name |
| 5a | `manage.py shell -c "import sentry_sdk; sentry_sdk.capture_message('staging-verify'); sentry_sdk.flush(5)"` under prod settings; check `/api/health/` | event in Sentry (env `staging`) with body/cookie/auth header/user **absent**; health shows `worker: ok`, and 503 when the worker is stopped | no event; any request body, cookie, auth header or user email visible |
| 5b | After the owner-approved merge: run "Uptime check" (workflow_dispatch); stop the API briefly; restore it | green run when healthy; exactly one `incident` issue when down; closed on recovery | no issue, duplicate issues, workflow never runs (check the `UPTIME_API_URL` variable) |

## 5. Evidence required (store redacted under `docs/release/evidence/` or link to it)
Per condition: the exact command (no secrets), exit code, full redacted output, UTC date, operator name, and:
1 provider usage line; 2 message headers (addresses redacted); 3 TLS summary (`curl -vI`: issuer, expiry, protocol) and both admin tests; 4 journal output, remote listing, age-header check, heartbeat screenshot; 6 both runs, restore duration and the 8-hex key fingerprint comparison; 5 Sentry event link + scrubbed JSON excerpt, health JSON before/during/after, uptime run and incident issue URLs.
A condition becomes PASS only with this evidence; otherwise it stays NOT VERIFIED (or FAIL if the check ran and failed).

## 6. Redaction
Remove or replace: every `*_KEY`, `*_PASSWORD`, `*_SECRET`, DSN, token, invite code, age identity, cookie/Authorization header, the credentials part of any `DATABASE_URL`, and email addresses other than the test inbox. Keep: names of variables, counts, status codes, timings, token counts, exit codes, 8-hex key fingerprint. Before committing evidence, search it: `grep -nEi 'sk-ant|AGE-SECRET-KEY|password|dsn|postgres://[^<]' <file>` must show nothing sensitive. If a secret leaks anywhere, rotate it immediately and say so in the log.

## 7. Recovery
- **Backup failed:** nothing is modified by a backup. Read `journalctl -u shafik-backup.service`, fix the cause (credentials, bucket permissions, `{file}` placeholder, disk space), re-run. Delete any partial remote object. Do not mark condition 4 PASS until a complete encrypted object exists off-host.
- **Restore failed:** the script only touches the *new* target database, and refuses to touch the one named in `DATABASE_URL`. Drop the throwaway (`DROP DATABASE restore_verify_<date>`), fix the cause, re-run with a fresh name.
  - checksum mismatch → fetch the object again; if it persists the backup is corrupt: take a new backup and treat the old one as unusable.
  - `failed>0` / wrong key → you used the wrong `FIELD_ENCRYPTION_KEY`. Compare the 8-hex fingerprint with the one recorded when the key was stored. **If the true key cannot be found, BYOK keys in that backup are permanently unrecoverable: record FAIL, do not regenerate the key to force a pass.**
  - `ok=0` → no BYOK credential existed when the backup ran; seed one and take a new backup.
  - pending migrations → the backup predates the deployed code; take a new backup or migrate the throwaway copy and say so.
- **Proxy/TLS misconfiguration:** correct the proxy/env via the normal Actions deploy and re-run condition 3 in full. A throttled IP clears after the window.
- **Test credential exposed:** revoke it at the provider and re-issue.

## 8. Final approval requirements
All of the following before anyone changes the decision from NO-GO:
1. All six rows in `STAGING_EVIDENCE_LOG.md` read PASS, each with an evidence reference that has been redacted and reviewed by a second person.
2. Condition 5b evidence exists, which requires the owner's explicit approval to merge PR #1 (not given).
3. `docs/release/PRIVATE_BETA_READINESS.md` is updated with the results and a new GO/NO-GO **for an invited, web-only private beta** (registration stays invite-only, `BILLING_MODE=disabled`, no desktop builds).
4. Open risks R1–R10 (M9 security review) are accepted in writing by the owner for the invited beta; the independent penetration test (G18) remains outstanding and must be consciously waived or scheduled.
5. The owner gives explicit written authorization for any deployment or invitation of external users.
