import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


APP_BRAND_NAME = os.environ.get("APP_BRAND_NAME", "Shafik AI")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "workspaces",
    "audit",
    "usage",
    "conversations",
    "memory",
    "agents",
    "tasks",
    "billing",
    "voice",
    "channels",
    "licenses",
    "ai_gateway",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.CorsMiddleware",
    "core.middleware.AdminLoginThrottleMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"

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
            ]
        },
    }
]

DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get(
            "DATABASE_URL", "postgres://shafik_ai:change-me-dev-only@localhost:5432/shafik_ai"
        ),
        conn_max_age=60,
    )
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_TIME_LIMIT = 300

WEB_ORIGIN = os.environ.get("WEB_ORIGIN", "http://localhost:3000")

# Number of reverse proxies we control in front of the API (0 = none: X-Forwarded-For is ignored).
TRUSTED_PROXY_COUNT = int(os.environ.get("TRUSTED_PROXY_COUNT", "0"))

REST_FRAMEWORK = {
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("THROTTLE_ANON", "300/min"),
        "user": os.environ.get("THROTTLE_USER", "600/min"),
        "login": os.environ.get("THROTTLE_LOGIN", "5/min"),
        "signup": os.environ.get("THROTTLE_SIGNUP", "10/hour"),
        "password_reset": os.environ.get("THROTTLE_PASSWORD_RESET", "5/hour"),
        "desktop_token": os.environ.get("THROTTLE_DESKTOP_TOKEN", "20/min"),
    },
}

# AI gateway: live calls are off unless explicitly enabled (never in M0/CI).
AI_DEFAULT_PROVIDER = os.environ.get("AI_DEFAULT_PROVIDER", "mock")
AI_ALLOW_LIVE_CALLS = env_bool("AI_ALLOW_LIVE_CALLS", False)
FREELLMAPI_ENABLED = env_bool("FREELLMAPI_ENABLED", False)

CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
}

EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "noreply@localhost")

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:3000")

_V = "django.contrib.auth.password_validation."
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": _V + "UserAttributeSimilarityValidator"},
    {"NAME": _V + "MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": _V + "CommonPasswordValidator"},
    {"NAME": _V + "NumericPasswordValidator"},
]

# --- M2: plan limits and default models (replaced by DB-driven plans in M4) ---
# Fallback only: the DB `billing.Plan` rows (seeded from these) are authoritative.
PLAN_LIMITS = {
    "free": {"daily_tokens": 20_000, "monthly_tokens": 300_000, "daily_messages": 30},
    "starter": {"daily_tokens": 100_000, "monthly_tokens": 2_000_000, "daily_messages": 200},
    "pro": {"daily_tokens": 400_000, "monthly_tokens": 8_000_000, "daily_messages": 1000},
}
PLAN_DEFAULT_MODELS = {"free": "mock-1", "starter": "mock-1", "pro": "mock-1"}
AI_MAX_OUTPUT_TOKENS = 512
FIELD_ENCRYPTION_KEY = os.environ.get("FIELD_ENCRYPTION_KEY", "")

# --- M3: agent caps, embeddings, digest schedule ---
AGENT_MAX_STEPS = 6
AGENT_MAX_TOKENS = 4000
EMBEDDING_DIM = 64
MEMORY_TOP_K = 3
CELERY_BEAT_SCHEDULE = {
    "daily-digest": {"task": "tasks.tasks.send_daily_digests", "schedule": 24 * 60 * 60},
    "subscription-sweep": {"task": "billing.tasks.sweep_subscriptions", "schedule": 60 * 60},
}

# --- M4: billing (sandbox only). "live" is refused until the owner approves it. ---
BILLING_MODE = os.environ.get("BILLING_MODE", "disabled")  # disabled | sandbox
BILLING_MOCK_PROVIDER = env_bool("BILLING_MOCK_PROVIDER", False)  # dev/test only
BILLING_MOCK_WEBHOOK_SECRET = os.environ.get("BILLING_MOCK_WEBHOOK_SECRET", "")
BILLING_WEBHOOK_TOLERANCE_SECONDS = 300
BILLING_GRACE_DAYS = 3
BILLING_TRIAL_DAYS = 7
BILLING_PERIOD_DAYS = 30
SSLCOMMERZ_STORE_ID = os.environ.get("SSLCOMMERZ_STORE_ID", "")
SSLCOMMERZ_STORE_PASSWORD = os.environ.get("SSLCOMMERZ_STORE_PASSWORD", "")
PADDLE_API_KEY = os.environ.get("PADDLE_API_KEY", "")
PADDLE_WEBHOOK_SECRET = os.environ.get("PADDLE_WEBHOOK_SECRET", "")
PADDLE_PRICE_IDS = {}  # plan code -> Paddle sandbox price id, set per environment
if BILLING_MODE not in {"disabled", "sandbox"}:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "BILLING_MODE must be 'disabled' or 'sandbox'. Live billing needs the owner's approval."
    )

# --- M5: voice ---
VOICE_PROVIDER = os.environ.get(
    "VOICE_PROVIDER", "mock"
)  # mock | openai (needs AI_ALLOW_LIVE_CALLS)
VOICE_MAX_CLIP_SECONDS = 60
VOICE_MAX_UPLOAD_BYTES = 2 * 1024 * 1024
VOICE_MAX_BYTES_PER_SECOND = 32_000  # generous opus/wav ceiling; used to catch under-declared clips
VOICE_TTS_CHARS_PER_SECOND = 15
VOICE_TTS_MAX_CHARS = 1500
VOICE_LANGUAGES = ("en", "bn")

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# --- M6: Telegram + email ---
TELEGRAM_MODE = os.environ.get("TELEGRAM_MODE", "disabled")  # disabled | mock | live
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
TELEGRAM_BOT_USERNAME = os.environ.get("TELEGRAM_BOT_USERNAME", "")
TELEGRAM_LINK_CODE_TTL_SECONDS = 600
TELEGRAM_LINK_MAX_ATTEMPTS = 5  # per Telegram user per 10 minutes
TELEGRAM_MAX_INPUT_CHARS = 4000
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")  # e.g. smtp.resend.com
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "465"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")  # Resend SMTP user is "resend"
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")  # Resend API key
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", True)

# --- M7: desktop (Tauri) ---
DESKTOP_ORIGINS = env_list(
    "DESKTOP_ORIGINS", "tauri://localhost,http://tauri.localhost,https://tauri.localhost"
)
DESKTOP_AUTH_CODE_TTL_SECONDS = 120
DESKTOP_DEVICE_ONLINE_SECONDS = 300
DESKTOP_TOKEN_IDLE_DAYS = 60  # unused device tokens stop working (sliding expiry)

# --- M9: per-account login lockout ---
LOGIN_MAX_FAILURES = int(os.environ.get("LOGIN_MAX_FAILURES", "10"))
LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
ADMIN_LOGIN_PER_MINUTE = int(os.environ.get("ADMIN_LOGIN_PER_MINUTE", "10"))

# --- M9.1: registration. Fail closed: invite-only unless explicitly "open" (dev/CI only). ---
REGISTRATION_MODE = os.environ.get("REGISTRATION_MODE", "invite")  # invite | open
if REGISTRATION_MODE not in {"invite", "open"}:
    from django.core.exceptions import ImproperlyConfigured as _IC

    raise _IC("REGISTRATION_MODE must be 'invite' or 'open'")

# --- M9.1: observability ---
SENTRY_DSN = os.environ.get("SENTRY_DSN", "")
SENTRY_ENVIRONMENT = os.environ.get("SENTRY_ENVIRONMENT", "")
SENTRY_RELEASE = os.environ.get("SENTRY_RELEASE", "")
HEALTH_REQUIRE_WORKER = env_bool(
    "HEALTH_REQUIRE_WORKER", False
)  # prod: true (beat+worker heartbeat)
WORKER_HEARTBEAT_MAX_AGE_SECONDS = 180
CELERY_BEAT_SCHEDULE["worker-heartbeat"] = {"task": "core.tasks.heartbeat", "schedule": 60}

from core import observability as _obs  # noqa: E402

_obs.init(SENTRY_DSN, SENTRY_ENVIRONMENT, SENTRY_RELEASE)

# Errors must reach stderr (container logs / log shipper) even with DEBUG off.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False}},
}
