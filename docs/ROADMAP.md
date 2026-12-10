# Roadmap — Shafik AI

One milestone per branch (`feat/mN-...`) and PR. A milestone is done only when every acceptance item passes in CI and the owner approves the merge.

## M0 — Foundation
- [x] Monorepo layout per ARCHITECTURE.md; placeholder READMEs for future folders
- [x] `docker compose up` starts db (pgvector), redis, api, worker, web; only api/web published on 127.0.0.1
- [x] Custom `accounts.User` (UUID) in first migration; `migrate` works on empty DB
- [x] `GET /api/health/` returns `{"status":"ok","db":"ok","redis":"ok"}`
- [x] Celery ping task runs
- [x] MockProvider returns identical output + token counts for identical input
- [x] Next.js home page shows API health
- [x] pytest, Vitest, one Playwright smoke test pass; ruff, eslint, tsc clean
- [ ] GitHub Actions CI green
- [x] `docs/LOCAL_SETUP.md` commands verified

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
- [x] LiteLLM adapter for at least one real provider, enabled only by env flag
- [x] BYOK: user saves an API key (encrypted), can test and delete it
- [x] Model registry + per-plan default model
- [x] Usage: reservation before call, settlement after, provider + model + tokens recorded
- [x] Daily/monthly limit blocks requests with a clear message (tested with MockProvider)
- [x] Markdown + code rendering sanitized (XSS test)

## M3 — Personal Agent
- [x] LangGraph runtime with Personal Agent; step and cost caps per run
- [x] Persona settings (name, personality, language Bangla/English, time zone, reading voice); chat greets by name with starter prompts
- [x] Memory: agent proposes saves, user can view/edit/export/delete; pgvector retrieval scoped to workspace
- [x] Tools: web search (read; free backends Tavily or self-hosted SearXNG behind one adapter, daily cap per workspace), reminders (write, approval), notes
- [x] Approval UI for non-read tools
- [x] Daily digest job (Celery beat) with on/off toggle
- [x] Tests: no memory leak across workspaces; tool risk policy enforced

## M3b — Custom skills and knowledge (see ADR 0001)
- [x] Skill model: name, trigger phrases, plain-language steps, optional daily schedule, allowed tools (web, notes, documents, reminders, memory today; mail and calendar tools join with G1/G2)
- [x] Skill runs use the same tool risk policy: read tools allowed, write/send create an Approval
- [x] "Test run" shows the result without sending anything
- [x] Knowledge base: upload PDF/DOCX/XLSX/TXT, chunk + embed into pgvector, retrieval scoped to workspace (scanned PDFs need OCR later)
- [x] Teach by example: saved sample replies
- [ ] "Learn my style from sent mails" (opt-in), moves to G1 because it needs Gmail
- [x] Admin-published skill templates; users copy them into their workspace
- [x] Skill and document counts limited per plan
- [x] Tests: skills and documents never leak across workspaces

## G1 — Gmail module (see ADR 0001)
- [x] Google OAuth connect/disconnect (PKCE, session-bound state); tokens encrypted at rest; disconnect revokes and deletes synced data
- [ ] Scopes: `gmail.readonly` (restricted) + `gmail.send` (sensitive); app runs in Google "Testing" mode until verification + CASA assessment pass
- [x] Incremental sync of message metadata + bodies needed for summaries (Celery, history API; mail older than 30 days is deleted)
- [x] AI inbox summary (Bangla/English) and important-mail detection with a visible reason
- [x] Mail goes only to models marked `private_data_ok`; otherwise refused, never moved to another model (ADR 0008)
- [x] AI reply drafts with To/CC/Subject; sent only after the user checks it and confirms Send
- [ ] New mails (not replies) drafted by the assistant from chat, with the same Send confirmation
- [x] Reply is sent from the mailbox the mail came to, in the same thread
- [x] Usage metered per plan (summaries, drafts, mailboxes)
- [ ] "Learn my style from sent mails" (opt-in)

## G1b — Office mailboxes
- [x] Google Workspace accounts through the same Google OAuth (admin may need to allow the app)
- [x] Microsoft 365 / Outlook via Microsoft identity platform + Graph (`Mail.Read`, `Mail.Send`): connect with PKCE, delta sync, AI summary/drafts, send via MIME (ADR 0009)
- [x] Other mail via IMAP/SMTP with an encrypted app password; common host settings auto-detected (ADR 0010)
- [ ] Unified inbox across mailboxes; per-mailbox memory/brief toggles; mailbox count limited per plan

## G2 — Calendar module
- [x] Google Calendar: Calendar page with today and the next 7 days; events read live, not stored (ADR 0011)
- [x] Assistant tools: `list_events` (read) and `create_event` (write, runs only after an Approval)
- [ ] Microsoft calendar, event updates, and today's events in the daily brief

## M4 — Subscriptions (sandbox only)
- [x] Plan + entitlements configurable in admin, BDT and USD prices (owner sets Starter/Pro limits and prices)
- [x] Entitlements cover AI messages, voice minutes, mailboxes, AI drafts, skills and knowledge documents
- [x] Admin view: users, subscriptions, payments, usage and AI cost per user (no mail content visible)
- [x] Billing provider interface; SSLCOMMERZ sandbox + Paddle sandbox adapters
- [x] Idempotent, signature-verified payment webhooks with replay protection
- [x] Subscription states: trial, active, past_due (grace), canceled
- [x] Append-only credit ledger; balance never negative (DB constraint + test)
- [x] `docs/COST_AND_PRICING.md`: how cost per user is measured (Admin overview)
- [ ] Measured cost per user and chosen prices (needs real usage and the owner's decision)
- [ ] `BILLING_MODE=live` only after owner approval

## M5 — Voice
- [x] Push-to-talk in browser, visible mic indicator, no always-on recording
- [x] Pluggable STT/TTS adapters (mock, Groq free tier, OpenAI; browser TTS picks bn-BD for Bangla). Live Bangla check waits for a `GROQ_API_KEY`
- [x] Voice minutes metered and limited per plan (Free: 30 min/month)

## M6 — Telegram and email
- [ ] Link Telegram account to workspace (one-time code)
- [ ] Webhook secret verified; idempotent update handling
- [ ] Chat with Personal Agent from Telegram, same limits
- [ ] Transactional email (Resend/SMTP) for signup, receipts, digest

## M7 — Windows desktop (Tauri)
- [x] Packaging proof of concept (signed installer plan documented in docs/DESKTOP.md; unsigned NSIS/MSI build on demand)
- [x] Login via browser handoff (device code, RFC 8628); uses cloud API only
- [x] Global hotkey (Ctrl+Shift+Space), floating bar, push-to-talk, approvals in the bar
- [ ] Allowlisted local actions (open app, media control) each behind user permission
- [ ] User-chosen folder access (read-only by default): explain a file, attach it to a drafted mail; send/delete/move always need approval
- [x] Device activation + revoke; plan device limit

## Later
Developer Agent (GitHub read-only first), Business Agent (mock adapters first), WhatsApp Business, organizations/teams, enterprise, public beta hardening (load + security testing, backup restore drill).
