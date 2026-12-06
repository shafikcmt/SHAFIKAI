# Roadmap — Shafik AI

One milestone per branch (`feat/mN-...`) and PR. A milestone is done only when every acceptance item passes in CI and the owner approves the merge.

## M0 — Foundation
- [x] Monorepo layout per ARCHITECTURE.md; placeholder READMEs for future folders
- [ ] `docker compose up` starts db (pgvector), redis, api, worker, web; only api/web published on 127.0.0.1
- [x] Custom `accounts.User` (UUID) in first migration; `migrate` works on empty DB
- [x] `GET /api/health/` returns `{"status":"ok","db":"ok","redis":"ok"}`
- [x] Celery ping task runs
- [x] MockProvider returns identical output + token counts for identical input
- [x] Next.js home page shows API health
- [x] pytest, Vitest, one Playwright smoke test pass; ruff, eslint, tsc clean
- [ ] GitHub Actions CI green
- [ ] `docs/LOCAL_SETUP.md` commands verified

## M1 — Accounts and workspaces
- [x] Sign up, login, logout, password reset (console email in dev)
- [x] Session cookie + CSRF; login rate-limited
- [x] Personal workspace auto-created on signup; roles model ready
- [x] Every tenant endpoint scoped; cross-workspace access test returns 404
- [x] AuditEvent written for auth events (no secrets in payload)
- [x] Dashboard shell (sidebar, settings page)

## M2 — Chat and model gateway
- [x] Create/list/delete conversations; messages persisted
- [x] SSE streaming with cancel; errors shown cleanly
- [x] LiteLLM adapter, enabled only by env flag (unit-tested against a fake `litellm`; **not yet exercised with a real provider key**)
- [x] BYOK: user saves an API key (encrypted), can test and delete it
- [x] Model registry + per-plan default model
- [x] Usage: reservation before call, settlement after, provider + model + tokens recorded
- [x] Daily/monthly limit blocks requests with a clear message (tested with MockProvider)
- [x] Markdown + code rendering sanitized (XSS test)

## M3 — Personal Agent
- [x] LangGraph runtime with Personal Agent; step and cost caps per run
- [x] Persona settings (name, personality, language Bangla/English)
- [x] Memory: agent proposes saves, user can view/edit/export/delete; pgvector retrieval scoped to workspace
- [x] Tools: web search (read; **mock results only, no live search provider yet**), reminders and notes (write, approval)
- [x] Approval UI for non-read tools
- [x] Daily digest job (Celery beat) with on/off toggle (digest is stored; delivery by email/Telegram comes in M6; `beat` compose service not yet run in Docker)
- [x] Tests: no memory leak across workspaces; tool risk policy enforced

## M4 — Subscriptions (sandbox only)
- [x] Plan + entitlements (Free/Starter/Pro) configurable in admin, BDT and USD prices
- [x] Billing provider interface; SSLCOMMERZ sandbox + Paddle sandbox adapters (**unit-tested with local signatures and mocked HTTP; not yet run against the real sandboxes**)
- [x] Idempotent, signature-verified payment webhooks with replay protection
- [x] Subscription states: trial, active, past_due (grace), canceled
- [x] Append-only credit ledger; balance never negative (DB constraint + test)
- [ ] `docs/COST_AND_PRICING.md` with measured cost per user and chosen prices (doc exists with method and provisional prices; **no cost has been measured**)
- [x] `BILLING_MODE=live` only after owner approval (enforced: `live` is refused by settings)

## M5 — Voice
- [x] Push-to-talk in browser, visible mic indicator, no always-on recording
- [x] Pluggable STT/TTS adapters; Bangla + English tested (**with the deterministic mock only; real recognition quality for Bangla is untested**)
- [x] Voice minutes metered and limited per plan

## M6 — Telegram and email
- [x] Link Telegram account to workspace (one-time code)
- [x] Webhook secret verified; idempotent update handling
- [x] Chat with Personal Agent from Telegram, same limits (**mock mode only; not tried against the real Telegram API**)
- [x] Transactional email (Resend/SMTP) for signup, receipts, digest (**tested with the in-memory backend only; not sent through a real SMTP/Resend account**)

## M7 — Windows desktop (Tauri)
- [x] Packaging proof of concept (signed installer plan documented) (**plan in `docs/DESKTOP_PACKAGING.md`; the Windows installer was never built, signed or run — only `cargo check` for Linux and `x86_64-pc-windows-gnu` and a manual-dispatch workflow**)
- [x] Login via browser handoff; uses cloud API only (**server flow + web page tested (pytest, Playwright with a simulated desktop); the Rust loopback listener is tested over real local sockets, but the full app login was never run**)
- [x] Global hotkey, floating bar, push-to-talk (**implemented, compiles; never executed — no Windows/WebView2 here**)
- [x] Allowlisted local actions (open app, media control) each behind user permission (**allowlist + approval gating tested server-side and in the Rust core; the native dialog and `SendInput`/process launch are untested**)
- [x] Device activation + revoke; plan device limit (**tested; limits 1/2/5 are provisional**)

## M9 — Public-beta hardening (private-beta release candidate)
- [x] Security review of the branch; critical/high findings fixed (`docs/security/M9-SECURITY-REVIEW.md`; **self-review, no independent pentest**)
- [x] Test evidence for API, web, Rust core (`docs/release/PUBLIC_BETA_READINESS.md`); **Windows desktop tests NOT run (no Windows)**
- [x] Browser handoff exercised end to end with the real Rust loopback listener on Linux; **never on Windows**
- [x] Load tests 10/25/50/100 users (`docs/perf/LOAD_TEST_M9.md`; mock provider, single node)
- [x] PostgreSQL backup/restore drill (`docs/ops/BACKUP_RESTORE.md`; no file storage exists; no PITR/scale test)
- [ ] Public beta: **NO-GO** — see the readiness report for failed gates

## Later
Developer Agent (GitHub read-only first), Business Agent (mock adapters first), WhatsApp Business, organizations/teams, enterprise, public beta hardening (load + security testing, backup restore drill).
