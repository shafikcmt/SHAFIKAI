"""Settings shared by every environment. Secrets come only from the environment."""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def env_bool(name: str, default: bool = False) -> bool:
    value = env(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in (env(name, default) or "").split(",") if item.strip()]


APP_BRAND_NAME = env("APP_BRAND_NAME", "Shafik AI")
ENVIRONMENT = env("ENVIRONMENT", "development")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "core",
    "ai_gateway",
    "workspaces",
    "audit",
    "usage",
    "conversations",
    "agents",
    "memory",
    "tasks",
    "search",
    "knowledge",
    "skills",
    "billing",
    "platform_admin",
    "mail",
    "calendars",
    "voice",
    "licenses",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", "postgres://shafik_ai:shafik_ai@localhost:5432/shafik_ai"),
        conn_max_age=60,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("bn", "Bangla")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Session cookie auth for the first-party web app (see ARCHITECTURE.md §6).
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "licenses.authentication.DeviceTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {
        "login": env("THROTTLE_LOGIN", "10/min"),
        "signup": env("THROTTLE_SIGNUP", "5/min"),
        "password_reset": env("THROTTLE_PASSWORD_RESET", "5/hour"),
        "voice": env("THROTTLE_VOICE", "20/min"),
        "device_start": env("THROTTLE_DEVICE_START", "10/hour"),
        "device_token": env("THROTTLE_DEVICE_TOKEN", "30/min"),
    },
}

REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
}

WEB_ORIGIN = env("WEB_ORIGIN", "http://localhost:3000")
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "no-reply@localhost")
PASSWORD_RESET_TIMEOUT = 60 * 60  # seconds
CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_TASK_ALWAYS_EAGER = False

# AI gateway: mock by default; live calls need an explicit opt-in (CLAUDE.md rule 8).
AI_DEFAULT_PROVIDER = env("AI_DEFAULT_PROVIDER", "mock")
AI_ALLOW_LIVE_CALLS = env_bool("AI_ALLOW_LIVE_CALLS", False)
FREELLMAPI_ENABLED = env_bool("FREELLMAPI_ENABLED", False)
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY")

# Agent (M3): caps per run so one message cannot loop or overspend.
AGENT_MAX_STEPS = int(env("AGENT_MAX_STEPS", "6"))
AGENT_MAX_COST_MICROS = int(env("AGENT_MAX_COST_MICROS", "50000"))  # 0.05 USD
# Web search (free-first): tavily (free plan, needs TAVILY_API_KEY) or searxng (self-hosted,
# no key, SEARXNG_URL). "none" turns it off.
WEB_SEARCH_BACKEND = env("WEB_SEARCH_BACKEND", "none")  # none | tavily | searxng | mock
TAVILY_API_KEY = env("TAVILY_API_KEY")
SEARXNG_URL = env("SEARXNG_URL")
WEB_SEARCH_DAILY_LIMIT = int(env("WEB_SEARCH_DAILY_LIMIT", "30"))  # per workspace

# Knowledge base (M3b): upload limit per file. Only extracted text is stored.
KNOWLEDGE_MAX_UPLOAD_MB = int(env("KNOWLEDGE_MAX_UPLOAD_MB", "5"))

# Billing (M4): sandbox only. "live" is refused until the owner approves real payments.
BILLING_MODE = env("BILLING_MODE", "disabled")  # disabled | sandbox
if BILLING_MODE not in {"disabled", "sandbox"}:
    raise ImproperlyConfigured(
        "BILLING_MODE must be 'disabled' or 'sandbox' (live is not allowed yet)."
    )
BILLING_CALLBACK_BASE_URL = env("BILLING_CALLBACK_BASE_URL", "http://localhost:8000")
BILLING_GRACE_DAYS = int(env("BILLING_GRACE_DAYS", "3"))
SSLCOMMERZ_STORE_ID = env("SSLCOMMERZ_STORE_ID")
SSLCOMMERZ_STORE_PASSWORD = env("SSLCOMMERZ_STORE_PASSWORD")
PADDLE_API_KEY = env("PADDLE_API_KEY")
PADDLE_WEBHOOK_SECRET = env("PADDLE_WEBHOOK_SECRET")
PADDLE_WEBHOOK_TOLERANCE_SECONDS = int(env("PADDLE_WEBHOOK_TOLERANCE_SECONDS", "300"))

# Gmail (G1). Google OAuth app stays in "Testing" mode until verification + CASA pass.
GOOGLE_OAUTH_CLIENT_ID = env("GOOGLE_OAUTH_CLIENT_ID")
GOOGLE_OAUTH_CLIENT_SECRET = env("GOOGLE_OAUTH_CLIENT_SECRET")
GOOGLE_OAUTH_REDIRECT_URI = env(
    "GOOGLE_OAUTH_REDIRECT_URI",
    f"{env('WEB_ORIGIN', 'http://localhost:3000')}/api/mail/google/callback/",
)
MAIL_SYNC_DAYS = int(env("MAIL_SYNC_DAYS", "14"))  # first sync looks back this far
MAIL_SYNC_MAX = int(env("MAIL_SYNC_MAX", "50"))  # messages fetched per sync run
MAIL_KEEP_DAYS = int(env("MAIL_KEEP_DAYS", "30"))  # synced mail older than this is deleted

CELERY_BEAT_SCHEDULE = {
    "deliver-due-reminders": {"task": "tasks.tasks.mark_due_reminders", "schedule": 60.0},
    "daily-digests": {"task": "tasks.tasks.build_daily_digests", "schedule": 15 * 60.0},
    "scheduled-skills": {"task": "skills.tasks.run_scheduled_skills", "schedule": 15 * 60.0},
    "expire-subscriptions": {"task": "billing.tasks.expire_subscriptions", "schedule": 60 * 60.0},
    "sync-mailboxes": {"task": "mail.tasks.sync_all_mailboxes", "schedule": 5 * 60.0},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Outlook / Microsoft 365 mail (G1c). Register an app in Microsoft Entra ID with the
# delegated permissions offline_access, User.Read, Mail.Read and Mail.Send.
MICROSOFT_OAUTH_CLIENT_ID = env("MICROSOFT_OAUTH_CLIENT_ID")
MICROSOFT_OAUTH_CLIENT_SECRET = env("MICROSOFT_OAUTH_CLIENT_SECRET")
MICROSOFT_OAUTH_TENANT = env("MICROSOFT_OAUTH_TENANT", "common")
MICROSOFT_OAUTH_REDIRECT_URI = env(
    "MICROSOFT_OAUTH_REDIRECT_URI",
    f"{env('WEB_ORIGIN', 'http://localhost:3000')}/api/mail/microsoft/callback/",
)

# Other mail over IMAP/SMTP with an app password (G1d). Off switch for servers that must not
# open outbound IMAP/SMTP connections.
MAIL_IMAP_ENABLED = env_bool("MAIL_IMAP_ENABLED", True)

# Google Calendar (G2) uses the same Google OAuth client as Gmail, with its own callback.
GOOGLE_CALENDAR_REDIRECT_URI = env(
    "GOOGLE_CALENDAR_REDIRECT_URI",
    f"{env('WEB_ORIGIN', 'http://localhost:3000')}/api/calendar/google/callback/",
)
CALENDAR_DAYS_AHEAD = int(env("CALENDAR_DAYS_AHEAD", "7"))

# Voice (M5). Speech-to-text runs on a pluggable backend; text-to-speech runs in the browser.
VOICE_STT_BACKEND = env("VOICE_STT_BACKEND", "mock")  # mock | groq | openai
VOICE_STT_MODEL = env("VOICE_STT_MODEL", "whisper-large-v3-turbo")
GROQ_API_KEY = env("GROQ_API_KEY")
OPENAI_API_KEY = env("OPENAI_API_KEY")
VOICE_MAX_SECONDS = int(env("VOICE_MAX_SECONDS", "60"))  # one push-to-talk recording
VOICE_MAX_BYTES = int(env("VOICE_MAX_BYTES", str(3 * 1024 * 1024)))

# Desktop app sign-in (device flow, M7)
DEVICE_CODE_TTL_SECONDS = int(env("DEVICE_CODE_TTL_SECONDS", "600"))
DEVICE_POLL_INTERVAL_SECONDS = int(env("DEVICE_POLL_INTERVAL_SECONDS", "5"))
