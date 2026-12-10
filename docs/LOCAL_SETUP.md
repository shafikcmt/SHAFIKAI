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

## Useful endpoints (DEBUG only)

`POST /api/dev/mock-completion/` with `{"prompt": "..."}` returns a deterministic MockProvider completion.
It is not routed when `DJANGO_DEBUG` is false.
