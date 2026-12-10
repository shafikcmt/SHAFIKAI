# Local setup — Shafik AI

Commands below were run and verified during M0.

## Option A: everything in Docker (recommended)

```bash
cp .env.example .env              # then change the passwords and secret key in .env
docker compose -f infra/docker-compose.yml up --build
```

- Web: http://localhost:3000 (shows "API: ok" when everything is healthy)
- API health: http://localhost:8000/api/health/ → `{"status":"ok","db":"ok","redis":"ok"}`
- Only `web` and `api` are published, and only on `127.0.0.1`. Postgres and Redis are on the internal network.
- Migrations run automatically when the `api` container starts.
- Check the Celery worker: `docker compose -f infra/docker-compose.yml exec worker celery -A config inspect ping`
- Stop: `docker compose -f infra/docker-compose.yml down` (add `-v` to also delete the database volume).

## Option B: run API and web directly

Needs Python 3.13 + [uv](https://docs.astral.sh/uv/), Node 22, a local PostgreSQL and Redis.

```bash
# API
cd apps/api
uv sync
export DATABASE_URL=postgres://shafik_ai:<password>@localhost:5432/shafik_ai
export REDIS_URL=redis://localhost:6379/0
uv run python manage.py migrate
uv run python manage.py runserver 127.0.0.1:8000
# Worker (second terminal, same env vars)
uv run celery -A config worker -l info

# Web (third terminal, from the repo root)
npm install
npm run web:dev                    # http://localhost:3000
```

## Tests and checks

```bash
# API (needs Postgres + Redis from the env vars above)
cd apps/api
uv run pytest
uv run ruff check . && uv run ruff format --check .

# Web (from the repo root)
npm run web:lint && npm run web:typecheck && npm run web:test

# E2E smoke test: API must be running on :8000
cd apps/web && npm run build && npx playwright test
```

## How the web app talks to the API (M1)

The browser only calls same-origin `/api/...`; Next.js rewrites those requests to Django
(`API_INTERNAL_URL`, default `http://localhost:8000`, set at build time). The session cookie stays
HttpOnly on the web origin and no CORS is needed. Unsafe requests send the `csrftoken` cookie as
`X-CSRFToken`; add the web origin to `CSRF_TRUSTED_ORIGINS` (dev settings already trust
`http://localhost:3000` and `http://127.0.0.1:3000`).

- Sign up: http://localhost:3000/signup → dashboard at `/app`, settings at `/app/settings`
- Password reset emails print to the API console in dev (`EMAIL_BACKEND` console backend).
- Login, signup and reset are rate limited per IP (`THROTTLE_LOGIN`, `THROTTLE_SIGNUP`,
  `THROTTLE_PASSWORD_RESET`); limits live in Redis.

## Chat, usage limits and API keys (M2)
- A fresh database already has the **Mock** model and a **Free** plan (20,000 tokens/day,
  300,000/month). Change limits, add models, or assign a plan to a workspace in `/admin/`.
- Chat runs on the mock model offline. Real models need `AI_ALLOW_LIVE_CALLS=true` plus either
  a platform key in `.env` (only for models marked "allow platform key") or the user's own key.
- Saving a user's own key (Settings → AI keys) needs `FIELD_ENCRYPTION_KEY` in `.env`:
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
  Changing this key later makes saved keys unreadable.
- Replies stream as Server-Sent Events. Gunicorn uses threaded workers so a stream does not
  block other requests; a reverse proxy in front must not buffer (`X-Accel-Buffering: no` is
  sent).

## Personal Agent (M3)
- Postgres needs the **pgvector** extension (the Docker image has it). Running Postgres
  directly: install `postgresql-16-pgvector` and let the dev role create extensions
  (`ALTER ROLE shafik_ai SUPERUSER;` on a dev machine only).
- Reminders and the daily brief run from Celery beat (`beat` service in Docker Compose).
- Offline testing with the mock model: put `[tool:NAME {"arg": "value"}]` in a chat message to
  make it call a tool, e.g. `[tool:save_note {"title": "Test"}]`.

## Skills and knowledge (M3b)
- Skills: Skills page → New skill, or copy a template (templates are published in Django admin).
  A trigger phrase in chat starts the skill; it can only use its ticked tools. Celery beat checks
  scheduled skills every 15 minutes; a due skill posts its result into a new chat.
- Knowledge: upload PDF/DOCX/XLSX/TXT up to `KNOWLEDGE_MAX_UPLOAD_MB` (default 5). Only the
  extracted text chunks are stored, not the file. Scanned PDFs (images only) are refused for now.
- Plan limits: `Plan.max_skills` and `Plan.max_documents` (Free: 3 and 5), editable in admin.

## Plans and billing (M4, sandbox only)
- Plans: Django admin → Usage → Plans (limits, `is_public`); prices: Billing → Plan prices
  (amount in paisa/cents; Paddle prices need the `pri_…` id from the Paddle sandbox).
- Turn on test payments with `BILLING_MODE=sandbox` plus sandbox credentials:
  SSLCOMMERZ store id/password from developer.sslcommerz.com, Paddle sandbox API key and
  notification secret. `BILLING_CALLBACK_BASE_URL` must be a URL the gateways can reach
  (for local tests use a tunnel). Paddle webhook URL: `/api/billing/webhooks/paddle/`.
- `BILLING_MODE=live` is refused at start-up until the owner approves real payments.

## Free services (default setup)
Everything runs free by default; each piece is a setting, so it can be upgraded later.
- **AI model:** the Free plan's default model is `gemini-flash-free` (Gemini free tier, price 0).
  It is used only when `AI_ALLOW_LIVE_CALLS=true` and `GEMINI_API_KEY` is set (free key from
  Google AI Studio). Otherwise chats use the offline mock model, which also costs nothing.
  On the free tier Google may use prompts to improve its products, so keep customer mail off it.
- **Web search:** set `WEB_SEARCH_BACKEND`:
  - `tavily` with a free-plan `TAVILY_API_KEY`, or
  - `searxng` with `SEARXNG_URL` pointing at a self-hosted SearXNG (no key; enable the JSON
    format in its `settings.yml`), or
  - `none` (default): the tool answers "not set up".
  `WEB_SEARCH_DAILY_LIMIT` (default 30) caps searches per workspace per day to stay inside free quotas.

## Useful endpoints (DEBUG only)

`POST /api/dev/mock-completion/` with `{"prompt": "..."}` returns a deterministic MockProvider completion.
It is not routed when `DJANGO_DEBUG` is false.
