# Staging verification runbook (M9.3)

Source of truth for *what* must pass: the six conditions in `docs/release/PRIVATE_BETA_READINESS.md` (M9.2).
Record results in `docs/release/STAGING_EVIDENCE_LOG.md`. **A condition is PASS only when the live command in its
section was run against the real service and its redacted output is recorded. Preflight output is not evidence.**
Release status stays **NO-GO** until all six are PASS.

Restrictions that apply throughout: `BILLING_MODE=disabled`; `REGISTRATION_MODE=invite`; no public signup; no desktop
builds; no production deploy; PR #1 stays a draft and unmerged. Staging is deployed only through GitHub Actions
(CLAUDE.md rule 12) — this runbook does not deploy anything.

## 0. Rules for every step
- **Secrets never go into chat, git, docs, issues, screenshots or CI logs.** Supply them from the host's secret store
  or a `chmod 600` env file that is not in the repo. Redact before pasting output (see "Redaction").
- Use *dedicated, low-limit, revocable* test credentials (LLM key, SMTP user). Revoke/rotate them after verification.
- Test with invited test accounts only, on a staging database. Never point any command at production data.
- Evidence = the command, its exit code, and redacted output, plus the UTC date and operator. "It looked fine" is not evidence.

### Redaction
Replace values for: any `*_KEY`, `*_PASSWORD`, `*_SECRET`, DSNs, `DATABASE_URL` (credentials part), age identities,
invite codes, session cookies, email addresses other than the test inbox. Keep names, counts, status codes, timings,
token counts and the 8-hex `FIELD_ENCRYPTION_KEY` fingerprint.

### Preflight (configuration only — run first, on the machine that will run each step)
```bash
python tools/ops/staging_preflight.py --env-file /secure/path/staging.env --check all
python tools/ops/staging_preflight.py --env-file /secure/path/staging.env --check llm     # or smtp,prod,backup,sentry,restore
```
It validates configuration shape, tool availability and obvious unsafe values (open registration, wildcard hosts, an age
*private* key on the backup host, a group-readable identity file...). It makes **no network calls**, never prints
secret values, and always ends with "NOT verification". Exit 0 = configuration looks ready; it proves nothing about
the live service. Some checks apply to different machines (backup host vs. restore host) — run `--check` per machine.

### Prerequisites to install on the operator/staging machine
Python 3.12 env with `pip install -r apps/api/requirements.txt -r apps/api/requirements-live.txt httpx` (litellm is
only in the "live" file), `age`, `postgresql-client` (`pg_dump`, `pg_restore`, `psql`), `jq`, `curl`.

---

## 1. Real Anthropic inference
**Objective:** one real call through the production `ai_gateway` LiteLLM adapter returns text and real token counts
(metering depends on them), for both `complete` and `stream`.

**Environment:** `AI_ALLOW_LIVE_CALLS=true` (for this one run only), `VERIFY_LLM_API_KEY=<dedicated low-limit Anthropic test key>`; app env otherwise as staging (`DJANGO_SETTINGS_MODULE=config.settings.prod`).

**Commands:**
```bash
cd apps/api
AI_ALLOW_LIVE_CALLS=true python ../../tools/ops/staging_preflight.py --check llm   # config only (the flag is checked, nothing is called)
AI_ALLOW_LIVE_CALLS=true python manage.py verify_live_llm --model claude-fast ; echo "exit=$?"
```
**Expected:** `complete: provider=anthropic ... in=<>0> out=<>=0> text='pong'`, `stream: chunks=N ... usage_reported=True`, `LIVE PROVIDER CHECK: PASS`, exit 0. Costs ≤ a few tokens.

**Failure indicators:** `Live AI calls are disabled`/missing key (configuration), 401/403 (bad key), a litellm import error (live requirements not installed), `Provider returned no usable token usage` (metering would be wrong → FAIL, do not proceed), exit ≠ 0.

**Evidence:** the full command output (the command never prints the key), exit code, date, provider dashboard screenshot/usage line showing the call (redacted).
**Precautions:** unset the variable afterwards (`unset VERIFY_LLM_API_KEY`); keep `AI_ALLOW_LIVE_CALLS` false in the staging env file; never run in CI. **Rollback:** revoke the test key.

## 2. Real SMTP delivery
**Objective:** the configured SMTP provider accepts and delivers mail, and failure handling works against the real provider.

**Environment:** `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_SSL`/`EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` (a domain you control; SPF/DKIM/DMARC configured).

**Commands:**
```bash
cd apps/api
python ../../tools/ops/staging_preflight.py --check smtp
python manage.py send_test_email <test-inbox-you-control> ; echo "exit=$?"
# real flow: password reset for an INVITED staging test user (delivery goes through Celery -> needs worker running)
python manage.py create_invite <test-user-email> && sign up via the staging web, then request a password reset
# failure handling: temporarily set a wrong EMAIL_HOST_PASSWORD, repeat send_test_email, restore the value
```
**Expected:** `SMTP CHECK: PASS`; the message arrives in the inbox (not spam); headers show SPF/DKIM/DMARC `pass`; the reset email arrives and its link works. With the wrong password: `SMTP authentication failed` and exit ≠ 0, and signup/login still work (email failure never breaks the request).

**Failure indicators:** `SMTP send failed`, message in spam or missing, any auth/DMARC `fail`, console backend refused.
**Evidence:** command output + exit codes, message headers with addresses redacted, timestamp of delivery.
**Precautions:** do not send to addresses you do not control. **Rollback:** restore the correct credential; rotate the SMTP password if it was ever exposed.

## 3. Staging TLS, proxy count and admin restriction
**Objective:** the real certificate/proxy chain is correct; throttles see real client IPs; `/admin/` is reachable only from the allow-list; invite-only is enforced at the edge-visible API.

**Environment:** the staging env file used by the API (for the settings-load step) and the proxy config derived from `infra/nginx/shafik.conf.example` (TLS, HSTS, admin allow-list, XFF overwritten with `$remote_addr`). `TRUSTED_PROXY_COUNT` must equal the **real** number of proxies in front of the API.

**Commands** (run the first from a machine *outside* the admin allow-list; run the admin positive check from inside it):
```bash
python tools/ops/staging_preflight.py --env-file /secure/staging.env --check prod
python tools/ops/check_prod_config.py --api https://<staging-api> --web https://<staging-web> \
   --http-url http://<staging-api> --env-file /secure/staging.env --expect-admin-blocked --probe-throttle ; echo "exit=$?"
curl -sS -o /dev/null -w '%{http_code}\n' https://<staging-api>/admin/login/     # outside allow-list: expect 403/404 (not 200)
# from an allow-listed network only: the admin login page loads, and 11 rapid bad logins are rate limited
```
**Expected:** every line `[PASS]` and exit 0: production settings load (invite, billing disabled, secure cookies), TLS handshake with a *trusted* certificate (no `--ca-bundle` workaround), HSTS ≥ 1 year, nosniff/frame headers, http→https redirect, registration mode `invite`, uninvited signup 403, `/admin/` blocked, dev endpoint 404, login throttle holds with spoofed `X-Forwarded-For`, web security headers.

**Failure indicators:** any `[FAIL]`. In particular the XFF-throttle check failing means `TRUSTED_PROXY_COUNT` is wrong (throttles bypassable or all users share one bucket) → fix the count/proxy config and re-run; an admin response of 200 from outside the allow-list; a self-signed or hostname-mismatched certificate.
**Evidence:** full output + exit code; `curl -vI` TLS summary (issuer, expiry, protocol); proxy config diff vs the example (no secrets); the admin check from both networks.
**Precautions:** the throttle probe sends ~8 failed logins from one IP — run it from a network you can afford to have temporarily rate-limited. **Rollback:** revert the proxy/env change through the normal GitHub Actions deploy; a throttled IP clears after the window.

## 4. Off-host encrypted backup
**Objective:** a backup is encrypted on the DB host, lands **off-host**, and only a holder of the separately stored age identity can read it.

**Environment (backup host):** `DATABASE_URL`, `BACKUP_AGE_RECIPIENT` (public `age1…` only), `BACKUP_UPLOAD_CMD` (contains `{file}`, e.g. `rclone copyto {file} remote:bucket/shafik/`), `BACKUP_HEARTBEAT_URL`, optional `BACKUP_FAIL_URL`. The age **identity and `FIELD_ENCRYPTION_KEY` must not exist on this host's backup job or in the bucket.**

**Commands:**
```bash
python tools/ops/staging_preflight.py --check backup
sudo systemctl start shafik-backup.service ; journalctl -u shafik-backup.service -n 30 --no-pager
# prove it is off-host and encrypted (use your provider's CLI), e.g.:
rclone lsl remote:bucket/shafik/ | tail -4
rclone copyto remote:bucket/shafik/<name>.dump.age /tmp/probe.age && head -c 40 /tmp/probe.age | head -1   # expect: age-encryption.org/v1 ; then rm /tmp/probe.age
sudo systemctl enable --now shafik-backup.timer && systemctl list-timers shafik-backup.timer
# dead-man's switch: confirm the heartbeat service saw the ping; disable the timer once and confirm the MISSED-backup alert fires
```
**Expected:** `backup ok: shafik-<stamp> (<size>, <secs>s, sha256 <prefix>...)`; both `.dump.age` and `.manifest.json` exist in the off-host target; the object starts with the age header (not a PostgreSQL dump); no plaintext dump on local disk; the timer is scheduled; the heartbeat is received.
**Failure indicators:** `BACKUP FAILED`, empty/missing remote object, plaintext magic (`PGDMP`) in the remote object, upload command error, no heartbeat.
**Evidence:** journal output, remote listing (names/sizes/times), the age-header check, timer listing, heartbeat dashboard screenshot.
**Precautions:** bucket must be private with lifecycle/retention (e.g. 30 days) and versioning; backup credentials write-only if the provider supports it. **Recovery:** if a run fails, fix and re-run the service; no data is modified by a backup.

## 5. Sentry error tracking and uptime alert
**Objective:** (a) a real error reaches Sentry with request bodies, cookies, headers and user data scrubbed; (b) the uptime check detects an outage, opens an incident issue, and closes it on recovery.

**Environment:** `SENTRY_DSN`, `SENTRY_ENVIRONMENT=staging`, `SENTRY_RELEASE=<sha>`, `HEALTH_REQUIRE_WORKER=true` (Celery worker **and beat** running). GitHub repository variable `UPTIME_API_URL=https://<staging-api>` (Settings → Variables → Actions; an owner action).

**Commands:**
```bash
python tools/ops/staging_preflight.py --check sentry
# (a) deliberate test events from the staging app host (uses the app's real init + scrubber):
cd apps/api && DJANGO_SETTINGS_MODULE=config.settings.prod python manage.py shell -c \
  "import sentry_sdk; sentry_sdk.capture_message('staging-verify-m9.3'); sentry_sdk.flush(5)"
# also trigger a real request-level error with a dummy body containing a fake secret string, then inspect the Sentry event JSON:
#   the request body, Cookie/Authorization headers, query string and user object must be absent/redacted.
curl -s https://<staging-api>/api/health/        # expect {"status":"ok", db/redis/migrations ok, worker ok}
# (b) uptime workflow: only runs from the DEFAULT branch, i.e. AFTER the owner approves and merges PR #1.
#     Until then trigger nothing; after merge:  Actions -> "Uptime check" -> Run workflow (workflow_dispatch)
#     stop the API (or worker) for >1 probe, expect an open issue labelled `incident`; restore it, expect the issue to close.
```
**Expected:** the Sentry event appears in the project under environment `staging` with the release; scrubbed fields confirmed in the event JSON; health shows `worker: ok` and goes 503 when the worker is stopped; the uptime workflow run is green when healthy, opens exactly one incident issue when down, and closes it on recovery.
**Failure indicators:** no event within a minute, any request body/cookie/auth header/user email visible in Sentry (**FAIL and rotate nothing public; fix the scrubber**), health 200 while the worker is down, no issue opened, duplicate issues.
**Evidence:** Sentry event link + redacted JSON excerpt showing scrubbed sections; health JSON before/during/after; uptime workflow run URLs and the incident issue URL.
**Note:** (b) cannot be verified before the owner-approved merge; keep that fact in the evidence log rather than marking PASS early. **Rollback:** unset `SENTRY_DSN` (SDK becomes a no-op); delete the test incident issue.

## 6. Staging restore with the separately stored `FIELD_ENCRYPTION_KEY`
**Objective:** a backup retrieved from the **off-host** target restores into a *new* database on staging, and BYOK credentials decrypt using the key retrieved from the **separate** key store (proving the key custody procedure works).

**Prerequisites:** the restore server must offer the `vector` extension (pgvector) to the restoring role, `DATABASE_URL` may carry `?sslmode=...` (kept on every connection), and before the condition-4 backup, save at least one BYOK test credential via the staging UI/API (use a dummy value) — otherwise the BYOK check is vacuous. The script defaults to `BYOK_MIN=1` so an empty table fails.

**Environment (restore host):** `DATABASE_URL` (server login that may `CREATE DATABASE`; the target is a **new** name), `AGE_IDENTITY=<path to identity file, chmod 600, retrieved from the key store>`, `FIELD_ENCRYPTION_KEY=<retrieved from the separate store>`.

**Commands:**
```bash
python tools/ops/staging_preflight.py --check restore         # shows the key FINGERPRINT: compare it with the fingerprint recorded when the key was stored
rclone copy remote:bucket/shafik/<name>.dump.age ./ && rclone copy remote:bucket/shafik/<name>.manifest.json ./
tools/ops/pg_restore_verify.sh <name>.dump.age <name>.manifest.json restore_verify_<date> ; echo "exit=$?"
# negative control (must FAIL): same command with a different (e.g. freshly generated) FIELD_ENCRYPTION_KEY
# cleanup:  psql -d postgres -c 'DROP DATABASE restore_verify_<date>'
```
**Expected:** `checksum ok`, `restored in <n>s`, `row counts match the manifest (<N> tables)`, `migrations: none pending`, `byok_credentials ok=<≥1> failed=0`, `RESTORE VERIFY: PASS`, exit 0; the negative control exits ≠ 0 with a BYOK failure.
**Failure indicators:** checksum mismatch (corrupt/tampered), row-count differences, pending migrations, `failed>0` or `ok=0` (wrong/missing key or no credentials), the script refusing the target name (it will not touch the database named in `DATABASE_URL`).
**Evidence:** full output of the positive run and the negative control, restore duration, backup size, the key fingerprint comparison (8 hex only), the identity/key retrieval method (not the values).
**Precautions:** the script **drops the target database first** — use a throwaway name; never a live one (it refuses the `DATABASE_URL` database name). Delete the restored database and local copies when done. **Recovery from a failed restore:** nothing in staging/production is modified; fix the cause and re-run with a fresh target name.

---

## Completion
When all six rows in `STAGING_EVIDENCE_LOG.md` are PASS with evidence, update `docs/release/PRIVATE_BETA_READINESS.md` with the results and a new GO/NO-GO for an **invited, web-only** private beta. Any FAIL or NOT VERIFIED row keeps the decision at **NO-GO**. Condition 5(b) additionally requires the owner's approval to merge, which this project's rules do not allow without an explicit instruction.
