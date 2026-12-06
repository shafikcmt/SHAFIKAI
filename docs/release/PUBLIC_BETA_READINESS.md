# Public-Beta Readiness Report (M9)

Branch `claude/blissful-goodall-7lquun`, from base `1c56745`. Nothing was deployed, merged or published; no PR exists.
Every "PASS" below was **executed in this session** unless it says otherwise; evidence is in the next section.

## Recommendation
- **Public beta: NO-GO.**
- **Private beta (invited testers, web only): GO, conditional** on the conditions at the end of this report.

## Release gates
| # | Gate | Status | Basis |
|---|---|---|---|
| G1 | Security review of whole branch; no open Critical/High | **PASS** (with limits) | 2 High + 7 Medium found and fixed (`docs/security/M9-SECURITY-REVIEW.md`). Self-review only |
| G2 | API tests, lint, migrations | **PASS** | 198 pytest pass; ruff + format clean; no pending migrations |
| G3 | Frontend lint/types/unit/build/e2e | **PASS** | eslint, tsc clean; 29 Vitest; build OK; 9/9 Playwright |
| G4 | Rust core tests | **PASS** | 15 tests; clippy clean |
| G5 | **Windows desktop tests** (build, install, hotkey, mic, local actions) | **FAIL — not run** | No Windows here. Only `cargo check`/`clippy` for Linux and `x86_64-pc-windows-gnu` (type-check, no link) |
| G6 | Windows auth + loopback OAuth end to end | **FAIL on Windows / PASS on Linux** | Real Rust PKCE + real loopback listener + real Chromium + real API pass (`desktop-real-listener.spec.ts`). The Tauri app itself (WebView2, Credential Manager, opener) was never run |
| G7 | Load 10/25/50/100 users | **PASS** (mock provider, 1 node) | 0 server errors; see `docs/perf/LOAD_TEST_M9.md` |
| G8 | PostgreSQL + file-storage backup/restore drill | **PASS** (mechanics) | Identical row counts, pgvector, migrations, BYOK decrypt. File storage: none exists. No PITR/offsite/scale/automation |
| G9 | Tenant isolation | **PASS** | Automated sweep over every `/api/` route, >100 cross-tenant probes |
| G10 | BYOK secrets | **PASS** (residual R3) | Encrypted, never echoed, audit-redacted, no silent fallback; no key rotation |
| G11 | Licensing / device activation | **PASS** | PKCE, limits under lock, revoke, idle expiry |
| G12 | Agent permissions | **PASS** | Approval gates, device actions PC-only, allow-list ×3 |
| G13 | Rate limits | **PASS** | Trusted-proxy IP, per-IP + per-account login, admin login, token endpoint, default anon/user throttles |
| G14 | Billing/usage enforcement | **PASS (sandbox/mock)** / **FAIL (real providers)** | Limit race fixed and measured (30/30). Real Paddle/SSLCOMMERZ webhooks never exercised; `BILLING_MODE=live` is refused |
| G15 | Docker Compose stack + GitHub Actions CI executed | **FAIL — not run** | No Docker daemon; CI never ran (workflows written, incl. new `security` job) |
| G16 | Real providers verified (LLM, voice, Telegram, SMTP/Resend) | **FAIL — not run** | No credentials/network; adapters tested with mocks only |
| G17 | Measured cost per user / pricing validated | **FAIL** | `docs/COST_AND_PRICING.md` unchanged; no measured provider cost |
| G18 | Independent penetration test | **FAIL — not done** | |
| G19 | Email verification, account deletion/export, ToS/privacy | **FAIL — not implemented** | R2, R9 |
| G20 | Monitoring/alerting/error tracking, automated backups | **FAIL — not implemented** | R11, backup automation |
| G21 | Signed Windows installer (Authenticode) | **FAIL — not done** | Plan only (`docs/DESKTOP_PACKAGING.md`) |

**Result (21 gates): 11 PASS (G1–G4, G7–G13) / 8 FAIL (G5, G15–G21) / 2 split (G6: Linux PASS, Windows FAIL; G14: sandbox PASS, real providers FAIL).** Public beta requires G5, G6, G14 (real), G15–G21 to pass.

## Test evidence (executed 2026-12-06, this container)
```
API pytest ............ 198 passed in 7.69s        (was 169 before M9; +29: sweeps, hardening, prod settings, desktop expiry)
ruff check / format ... All checks passed / 157 files already formatted
makemigrations --check  No changes detected
bandit -ll ............ no medium/high findings (1 accepted provider-mandated MD5 flagged usedforsecurity=False)
pip-audit ............. No known vulnerabilities found
web eslint / tsc ...... clean / clean
vitest ................ 8 files, 29 tests passed
npm audit (prod) ...... found 0 vulnerabilities
Playwright e2e ........ 9 passed (auth, agent, billing, channels, chat, desktop, desktop-real-listener, smoke, voice)
rust core cargo test .. 15 passed; clippy clean
tauri shell ........... cargo check + clippy OK (linux); cargo check OK (x86_64-pc-windows-gnu)  -- compile only
cargo audit ........... 0 vulnerabilities, 4 allowed "unmaintained" warnings (R10)
load tests ............ 10/25/50/100 users: 0 server errors (docs/perf)
limit race ............ 120 parallel / limit 30 -> exactly 30 OK (3/3 runs)   [35 before the fix]
backup/restore drill .. row counts identical on 38 tables; BYOK decrypt OK; wrong key refused
```
Environment for the Playwright run: local Postgres 16+pgvector, Redis, `runserver`, `next start` (production build), Chromium from `/opt/pw-browsers`.

## What changed in M9 (for reviewers)
Fixes: trusted-proxy client IP; per-account login lockout; admin-login throttle; default anon/user DRF throttles; message- and voice-limit race; billing amount/currency check; prod startup validation; async password-reset email; device-token idle expiry; web security headers; webhook robustness.
Added: `tests/test_security_sweep.py`, `tests/test_hardening.py`, expanded `tests/test_prod_settings.py`, `apps/web/e2e/desktop-real-listener.spec.ts`, `apps/desktop/core/examples/login_probe.rs`, `tools/loadtest/*`, `tools/ops/backup_restore_drill.sh`, CI `security` job, docs under `docs/security`, `docs/ops`, `docs/perf`, `docs/release`.
Behaviour changes to know about: login returns 429 after 10 failures/account/15 min; API default throttle 300/min anonymous, 600/min per user (env-tunable); production now refuses to start without `WEB_ORIGIN`, `CSRF_TRUSTED_ORIGINS` (https) and `TRUSTED_PROXY_COUNT`; desktop tokens expire after 60 idle days.

## Private-beta release candidate
**Scope:** web app + Telegram (optional), invited users, `BILLING_MODE=disabled`, platform AI limited to the mock/free route or users' own BYOK keys, desktop app **excluded** until G5/G6 pass on Windows.
**Conditions (all required):**
1. Run CI on a PR and get it green (G15) — not done here; do **not** merge without the owner's approval.
2. Deploy only through GitHub Actions to an environment behind TLS and a reverse proxy; set `TRUSTED_PROXY_COUNT` to the real proxy count; restrict `/admin/` to a VPN/IP allow-list.
3. Back up Postgres on a schedule off-host, store `FIELD_ENCRYPTION_KEY` separately, and repeat the drill on the target host.
4. Invite-only signups (R2: no email verification) — keep the tester list closed.
5. Add error tracking/uptime alerts before inviting anyone (G20).
6. Verify one real provider path (LLM or BYOK test call) and SMTP delivery in staging.
Rollback: redeploy the previous tag via the same workflow; DB migrations in M9 are none (no schema change), so rollback needs no data migration.

## Remaining risks
See `docs/security/M9-SECURITY-REVIEW.md` R1–R11. The ones that block public beta: R2 (no email verification), R6 (real provider behaviour unverified, incl. the new amount check against real Paddle/SSLCOMMERZ payloads), R9 (no deletion/export), R11 (no monitoring), plus G5/G6/G18.
