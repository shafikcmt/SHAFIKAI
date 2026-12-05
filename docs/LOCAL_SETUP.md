# Local setup

Two ways to run Shafik AI locally. Everything uses mock AI only; no real keys are needed.

Prerequisites: Docker + Docker Compose v2 (option A), or Python 3.13, Node 22, PostgreSQL 16 and Redis 7 (option B).

## A. Docker Compose (whole stack)

```bash
cp .env.example .env   # optional; compose has safe dev defaults
```

```bash
docker compose -f infra/docker-compose.yml up --build
```

Services: `db` (pgvector/pg16), `redis`, `api` (runs migrations, then gunicorn), `worker` (Celery), `web`.
Only `api` (127.0.0.1:8000) and `web` (127.0.0.1:3000) are published, both on loopback. `db` and `redis` are internal only.

Check it:

```bash
curl -s http://127.0.0.1:8000/api/health/
```

Expected: `{"status": "ok", "db": "ok", "redis": "ok"}`. Then open http://127.0.0.1:3000 and look for `API: ok`.

Stop and wipe data:

```bash
docker compose -f infra/docker-compose.yml down -v
```

## B. Without Docker

### API

Create the database (once). Adjust for how you run Postgres; this creates the role/db the dev settings expect:

```bash
createuser --createdb shafik_ai
createdb -O shafik_ai shafik_ai
psql -c "ALTER ROLE shafik_ai PASSWORD 'change-me-dev-only'"
```

```bash
cd apps/api
pip install -r requirements-dev.txt
export DJANGO_SETTINGS_MODULE=config.settings.dev
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Celery worker (second terminal, same `apps/api` dir and env):

```bash
celery -A config worker -l info
```

Ping task from a Django shell (`python manage.py shell`):

```python
from core.tasks import ping
print(ping.delay().get(timeout=10))   # pong
```

Mock completion (dev only; route exists only when `DJANGO_DEBUG=true`):

```bash
curl -s -X POST http://127.0.0.1:8000/api/dev/mock-completion/ \
  -H 'Content-Type: application/json' -d '{"prompt": "hello world"}'
```

### Web

```bash
cd apps/web
npm ci
npm run dev        # http://localhost:3000, expects the API on :8000
```

Override the API address with `API_INTERNAL_URL` (server-side) if needed.

## Tests and lint

API (needs Postgres and Redis running; `DATABASE_URL` / `REDIS_URL` override defaults):

```bash
cd apps/api
pytest
ruff check . && ruff format --check .
```

Web:

```bash
cd apps/web
npm run lint && npm run typecheck && npm test
```

E2E smoke test (the API must be running on :8000; the test builds and starts the web app itself):

```bash
cd apps/web
npx playwright install chromium   # first time only
npx playwright test --trace off
```

Set `PLAYWRIGHT_CHROMIUM_PATH` to use an existing Chromium binary, or `E2E_BASE_URL` to test an already-running stack (e.g. the compose one).

## Production settings

`DJANGO_SETTINGS_MODULE=config.settings.prod` refuses to start unless `DJANGO_SECRET_KEY` (real, 32+ chars), `DATABASE_URL`, `FIELD_ENCRYPTION_KEY` and `DJANGO_ALLOWED_HOSTS` are set, and `FREELLMAPI_ENABLED` is false. Deploys happen only through GitHub Actions (not part of M0).

## Not yet verified in the M0 session

See the M0 report: the Docker Compose stack could not be started in the build environment (Docker Hub rate-limited image pulls), so option A is untested end to end.
