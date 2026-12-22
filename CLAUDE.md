# CLAUDE.md — Shafik AI

## Product
Cloud-first Personal AI Agent, sold by subscription (Free / Starter / Pro; BDT + USD).
Clients: web (Next.js) first, Telegram later, Windows desktop (Tauri thin client) later.
Brand name is configurable (`APP_BRAND_NAME`); do not hardcode "Nexora" or any brand.

## Source of truth
- `docs/HANDOFF.md` — start here in a new session: current state, owner decisions, what is next
- `docs/ARCHITECTURE.md` — system design
- `docs/ROADMAP.md` — milestones and acceptance criteria
Keep docs in sync with code. Record big decisions in `docs/adr/NNNN-title.md`.

## Stack
Next.js + TypeScript + Tailwind + shadcn/ui · Django + DRF · Celery + Redis · PostgreSQL + pgvector · LiteLLM (behind our own gateway interface) · LangGraph (from M3) · Docker Compose · GitHub Actions.
Modular Django monolith. No microservices unless an isolation boundary needs it.

## Commands
(verified in M0; full guide in `docs/LOCAL_SETUP.md`)
- API tests: `cd apps/api && uv run pytest` (needs `DATABASE_URL` + `REDIS_URL`)
- API lint: `cd apps/api && uv run ruff check . && uv run ruff format --check .`
- Web: `npm run web:lint && npm run web:typecheck && npm run web:test` (from repo root)
- E2E: `cd apps/web && npm run build && npx playwright test` (API running on :8000)
- Stack: `docker compose -f infra/docker-compose.yml up --build` (after `cp .env.example .env`)

## Hard rules
1. Work on a feature branch per milestone (`feat/mN-short-name`). Never commit to `main`.
2. Never deploy or enable real payments without the owner's explicit OK. Standing OK from the owner (2026-12-10): push each milestone branch, open its PR and merge it into `main` yourself once CI is green; do not wait for the owner to merge.
3. No secrets in git, logs, test fixtures, or the browser bundle. Use `.env` (gitignored); update `.env.example` with placeholders only.
4. Django owns auth, permissions, tenant isolation, billing, and usage limits. The browser never talks to an AI provider directly and never sees provider keys.
5. Every DB query on tenant data is scoped by workspace. Add a test proving cross-workspace access is denied for every new endpoint.
6. AI calls go through `ai_gateway` only. Every call: budget check before, usage event after, provider + model recorded.
7. Never silently fall back from a BYOK/free model to a platform-paid model.
8. Tests use the deterministic MockProvider. No live AI API calls in CI.
9. Agent tools: read-only by default. Anything that writes, sends, spends, or touches the PC needs an approval gate. No arbitrary shell execution.
10. UUID primary keys, timezone-aware timestamps, idempotency keys on webhooks and payments, money stored as integer minor units with currency.
11. Do not claim tests pass unless you ran them in this session. Report failures honestly.
12. Deploys happen only through GitHub Actions, never by manual server commands.

## UI rule (owner)
Every screen must look smart, professional and standard, and stay the same as the approved design canvas (dark PA hub look). Use the tokens and primitives in `docs/DESIGN_SYSTEM.md`; no raw colours or ad-hoc styles. Check new screens with screenshots at desktop and 375px before calling them done.

## Style
- Python: ruff, type hints, small apps under `apps/api/<module>/`.
- TS: strict mode, server components by default, API calls through `packages/api-client`.
- Commits: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
