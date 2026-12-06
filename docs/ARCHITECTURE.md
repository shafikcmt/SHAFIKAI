# Architecture — Shafik AI

## 1. Product shape
- **Cloud-first Personal AI Agent** with subscription plans (Free / Starter / Pro; BDT + USD).
- One backend (Django) serves every client: Web (M0+), Telegram (M6), Windows desktop via Tauri (M7).
- Desktop is a **thin client** of the cloud API. It does not bundle Django or Postgres. It adds only a global hotkey, a floating bar, push-to-talk, and a small allowlist of local PC actions.
- Team/organization, Developer Agent, Business Agent and WhatsApp come after the personal product is selling.

## 2. High-level diagram
```
 Web (Next.js) ─┐
 Telegram bot  ─┼──HTTPS──> Django API (auth, tenants, limits, billing)
 Desktop(Tauri)─┘                │
                                 ├── PostgreSQL + pgvector (data, memory)
                                 ├── Redis ── Celery workers (agent runs, digests, reminders, webhooks)
                                 └── ai_gateway ──> Mock | LiteLLM ──> OpenAI / Anthropic / Gemini / Ollama
```

## 3. Repository layout
```
apps/web            Next.js app (App Router, TS, Tailwind, shadcn/ui)
apps/api            Django project (config/ + domain apps)
apps/desktop        Tauri 2 thin client (M7): `core/` tested Rust logic, `src-tauri/` shell, `ui/`
packages/api-client Typed client generated from the OpenAPI schema
packages/shared-types
infra/              docker-compose.yml, Dockerfiles
docs/               ARCHITECTURE, ROADMAP, LOCAL_SETUP, adr/
.github/workflows/  CI
```
Future-only folders contain just a README saying what will go there.

## 4. Django apps (modular monolith)
| App | Owns | From |
|---|---|---|
| `accounts` | Custom User (UUID), auth, sessions | M0/M1 |
| `workspaces` | Workspace, Membership, roles (Owner/Admin/Member/Viewer) | M1 |
| `audit` | AuditEvent with redaction | M1 |
| `ai_gateway` | Provider interface, MockProvider, LiteLLM adapter, model registry, BYOK credentials (encrypted) | M0/M2 |
| `usage` | UsageEvent, UsageReservation, plan limits check | M2 |
| `conversations` | Conversation, Message, AgentRun, SSE streaming | M2 |
| `agents` | LangGraph runtime, Personal Agent, tool registry, approvals | M3 |
| `memory` | MemoryItem (pgvector), save/edit/export/delete | M3 |
| `tasks` | Reminders, scheduled jobs, daily digest | M3 |
| `billing` | Plan, Subscription, Payment, CreditLedger, provider adapters (SSLCOMMERZ, Paddle) | M4 |
| `voice` | STT/TTS adapters, voice session limits | M5 |
| `channels` | Telegram, email, webhook events, idempotency | M6 |
| `licenses` | Desktop device activation (PKCE handoff), device tokens, revoke | M7 |

## 5. Key flows
**Chat request (M2+):** browser → `POST /api/conversations/{id}/messages/` (session cookie + CSRF) → permission + workspace check → plan limit + budget **reservation** → Celery/stream runs `ai_gateway` → SSE tokens to browser → **settle** usage event (provider, model, tokens, cost) → audit.

**Model routing:** workspace policy picks a model by capability, plan, and BYOK availability. Fallback only to a model the policy explicitly allows. Never BYOK/free → platform-paid silently.

**Agent tools (M3+):** each tool declares `risk` (`read`, `write`, `send`, `spend`, `device`). `read` runs if the workspace enabled it; everything else creates an `Approval` the user must accept.

## 6. Tenancy and security
- Every tenant row has `workspace_id`; querysets go through a `for_workspace()` manager; tests assert cross-workspace 404.
- Session cookies (HttpOnly, Secure in prod, SameSite=Lax) + CSRF. Auth endpoints rate-limited.
- BYOK keys encrypted at rest (`FIELD_ENCRYPTION_KEY`), never returned to the browser after save, never logged.
- Webhooks: signature check + timestamp window + idempotency key table.
- Docker: only `web` and `api` published, on `127.0.0.1`. DB and Redis on internal network.
- Prod settings fail closed: missing secret key, DB URL, or encryption key → app refuses to start. `FREELLMAPI_ENABLED` must be false in production.

## 7. Cost control (core to subscription profit)
- Default model per plan is a low-cost fast model; premium models only on Pro or BYOK.
- Hard daily + monthly limits per plan (messages, tokens, voice minutes). At the limit, requests stop with a clear message.
- Per-run step and cost caps for agents.
- Prices decided in M4 from measured cost per active user, documented in `docs/COST_AND_PRICING.md`.

## 8. Data conventions
UUID PKs · `created_at/updated_at` timezone-aware · money as integer minor units + currency code · append-only ledgers (charges/refunds never edited) · idempotency keys on payments/webhooks · indexes on `(workspace_id, created_at)`.

## 9. Deployment (later)
GitHub Actions builds images and deploys on approved release. No manual server commands. Daily Postgres backups with a documented restore test before public beta.
