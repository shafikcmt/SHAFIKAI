# M0 Kickoff Prompt

Notun session er prothom message e nicher PROMPT block ta paste korun.

---
PROMPT (copy from here)
---

You are working on **Shafik AI**, a cloud-first Personal AI Agent sold on subscription (Free / Starter / Pro, BDT + USD). A Windows desktop app (Tauri) comes later as a thin client of the cloud API.

Read `CLAUDE.md`, `docs/ARCHITECTURE.md` and `docs/ROADMAP.md` first. They are the source of truth. If they conflict with this prompt, ask me.

Task: implement **M0 — Foundation** only, exactly as defined in `docs/ROADMAP.md`.

Steps:
1. Inspect the repo (branch, files, git status). Do not overwrite existing work.
2. Give me a short plan (files you will create, commands you will run). Then proceed without waiting unless something is ambiguous.
3. Create branch `feat/m0-foundation`.
4. Build:
   - Monorepo layout from ARCHITECTURE.md (future folders get only a README placeholder).
   - `apps/api`: Django 5 + DRF, settings split (base/dev/test/prod), prod settings fail closed if secrets are missing, custom `accounts.User` (UUID pk) in the first migration, `GET /api/health/` checking DB + Redis, Celery app with one ping task.
   - `apps/api/ai_gateway`: provider interface + deterministic `MockProvider` (same input gives same output, token counts returned). `POST /api/dev/mock-completion/` available only when DEBUG.
   - `apps/web`: Next.js (App Router) + TypeScript + Tailwind + shadcn/ui, one page showing API health status.
   - `infra/docker-compose.yml`: postgres (pgvector image), redis, api, worker, web. Ports bound to `127.0.0.1` only; Postgres and Redis not published to host.
   - Tests: pytest-django (health, user model, mock provider determinism), web unit test (Vitest), one Playwright smoke test (home page shows "API: ok").
   - Lint: ruff (Python), eslint + tsc (web).
   - `.github/workflows/ci.yml`: lint + test for api and web, with postgres/redis services.
   - `docs/LOCAL_SETUP.md` with exact commands.
5. Run: migrations from empty DB, all tests, lints, `docker compose up` health check. Fix failures.
6. Make small focused commits. Push the branch. Do NOT open a PR or merge until I say so.
7. Final report: what worked (with command output), what failed, what could not be verified, and what M1 needs.

Rules: no real secrets anywhere, no live AI API calls (mock only), no payments, no deploy.
