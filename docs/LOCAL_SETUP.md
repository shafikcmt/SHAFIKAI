# Local setup

## Full stack (Docker)
```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
```
- Web: http://127.0.0.1:3000 (shows `API: ok`)
- API health: http://127.0.0.1:8000/api/health/
- Postgres and Redis are **not** published to the host.

## API without Docker
Needs Postgres and Redis reachable via `DATABASE_URL` / `REDIS_URL`.
```bash
cd apps/api
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgres://shafik_ai:change-me-dev-only@localhost:5432/shafik_ai
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```
Tests and lint:
```bash
cd apps/api && pytest && ruff check .
```

## Web without Docker
```bash
cd apps/web
npm ci
npm run lint && npm run typecheck && npm test
API_INTERNAL_URL=http://127.0.0.1:8000 npm run build
```
E2E (API running, then `npm run start` is launched by Playwright):
```bash
cd apps/web && npx playwright install chromium && API_INTERNAL_URL=http://127.0.0.1:8000 npx playwright test
```
Set `CHROMIUM_PATH` to use an already-installed Chromium.

## Dev-only mock completion
With `DJANGO_DEBUG=true`:
```bash
curl -s -X POST localhost:8000/api/dev/mock-completion/ -H 'content-type: application/json' -d '{"prompt":"hello"}'
```

## Auth (M1)
Browser flows use the session cookie + CSRF token (`GET /api/auth/csrf/`). Use one host consistently
(e.g. everything on `127.0.0.1`): set `WEB_ORIGIN`, `CSRF_TRUSTED_ORIGINS` and `NEXT_PUBLIC_API_BASE_URL`
to match. Password-reset emails print to the API console in dev (`console` email backend).

## Chat and BYOK (M2)
Chat works out of the box with the deterministic mock model. For real providers (optional):
```bash
pip install -r apps/api/requirements-live.txt
export AI_ALLOW_LIVE_CALLS=true   # plus OPENAI_API_KEY / ANTHROPIC_API_KEY for platform-paid models
```
Users can instead save their own key in Settings (BYOK). Dev derives an encryption key automatically;
production requires `FIELD_ENCRYPTION_KEY`.

## Billing sandbox (M4)
Default is `BILLING_MODE=disabled`. For local testing set `BILLING_MODE=sandbox` (dev settings enable the mock
provider): Billing page -> Choose a plan -> "Sandbox checkout" -> simulate success/failure. No real money moves.
The dev simulator is available only with `DEBUG` and the mock provider, and signs a real webhook internally.
Signup/login rate limits can be raised for local e2e runs with `THROTTLE_SIGNUP=1000/hour`.

## Voice (M5)
Works with the mock voice provider by default (`VOICE_PROVIDER=mock`): hold the mic button in Chat, release to
transcribe into the message box; "Read aloud" plays a short test tone. For real speech set
`VOICE_PROVIDER=openai`, `AI_ALLOW_LIVE_CALLS=true` and an OpenAI key (platform key or the user's BYOK key).
Playwright uses Chromium's fake microphone (`--use-fake-device-for-media-stream`), so no hardware is needed.

## Telegram and email (M6)
Dev defaults to `TELEGRAM_MODE=mock`: bot replies are kept in memory (not sent to Telegram), and the webhook secret is
`dev-only-telegram-secret`. Link flow: Channels -> Generate link code, then simulate the bot:
```bash
curl -s -X POST localhost:8000/api/channels/telegram/webhook/ -H 'content-type: application/json' \
  -H 'X-Telegram-Bot-Api-Secret-Token: dev-only-telegram-secret' \
  -d '{"update_id": 1, "message": {"text": "/link ABCD2345", "chat": {"id": 42, "type": "private"}, "from": {"id": 42, "is_bot": false, "username": "me"}}}'
```
For a real bot: create one with @BotFather, set `TELEGRAM_MODE=live`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`
(random string) and `TELEGRAM_BOT_USERNAME`, then register the public HTTPS URL with
`python manage.py telegram_set_webhook https://<host>/api/channels/telegram/webhook/` (from the deploy workflow).
Email in dev prints to the console. For Resend SMTP set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`,
`EMAIL_HOST=smtp.resend.com`, `EMAIL_HOST_USER=resend`, `EMAIL_HOST_PASSWORD=<api key>`, `DEFAULT_FROM_EMAIL=<verified sender>`.

## Desktop client (M7)
Server side needs nothing extra: `DESKTOP_ORIGINS` (default Tauri origins) and `THROTTLE_DESKTOP_TOKEN` (default `20/min`) are optional.
Device limits per plan are editable in the Django admin (`Plan.device_limit`).
Rust core tests run anywhere: `cd apps/desktop/core && cargo test`. The Windows app itself must be built/run on Windows (see `docs/DESKTOP_PACKAGING.md`).
Try the handoff without the app by opening `/dashboard/desktop/authorize?redirect_uri=http://127.0.0.1:53682/callback&code_challenge=<43-char S256>&state=<8+ chars>` while logged in.
