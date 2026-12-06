"""Production settings. Fail closed: refuse to start if required secrets are missing."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env_bool, env_list

_REQUIRED = (
    "DJANGO_SECRET_KEY",
    "DATABASE_URL",
    "FIELD_ENCRYPTION_KEY",
    "DJANGO_ALLOWED_HOSTS",
    "WEB_ORIGIN",
    "CSRF_TRUSTED_ORIGINS",
    "REGISTRATION_MODE",  # explicit: must be "invite" during the private beta
    "TRUSTED_PROXY_COUNT",  # explicit: 0 = no proxy, 1 = one reverse proxy ...
)
_missing = [name for name in _REQUIRED if not os.environ.get(name)]
if _missing:
    raise ImproperlyConfigured(f"Missing required environment variables: {', '.join(_missing)}")

DEBUG = False
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

if env_bool("FREELLMAPI_ENABLED", False):
    raise ImproperlyConfigured("FREELLMAPI_ENABLED must be false in production")

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
FIELD_ENCRYPTION_KEY = os.environ["FIELD_ENCRYPTION_KEY"]

if env_bool("BILLING_MOCK_PROVIDER", False):
    raise ImproperlyConfigured("BILLING_MOCK_PROVIDER must be false in production")

if TELEGRAM_MODE == "mock":  # noqa: F405
    raise ImproperlyConfigured("TELEGRAM_MODE must not be 'mock' in production")
if TELEGRAM_MODE == "live" and not (TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET):  # noqa: F405
    raise ImproperlyConfigured(
        "TELEGRAM_MODE=live needs TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET"
    )
if EMAIL_BACKEND.endswith("console.EmailBackend"):  # noqa: F405
    raise ImproperlyConfigured("Set a real EMAIL_BACKEND (e.g. SMTP) in production")

# --- M9 hardening: validate what would otherwise fail late or open ---
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure") or "dev-only" in SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a long random value (50+ chars)")
try:
    from cryptography.fernet import Fernet

    Fernet(FIELD_ENCRYPTION_KEY.encode())
except Exception as exc:  # noqa: BLE001
    raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY must be a valid Fernet key") from exc
if not WEB_ORIGIN.startswith("https://"):  # noqa: F405
    raise ImproperlyConfigured("WEB_ORIGIN must be an https:// origin in production")
if any(not o.startswith("https://") for o in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured("CSRF_TRUSTED_ORIGINS must all be https:// in production")
if any(h in {"*", ""} for h in ALLOWED_HOSTS):
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must list explicit hosts")
if BILLING_MODE == "sandbox" and not (PADDLE_WEBHOOK_SECRET or SSLCOMMERZ_STORE_PASSWORD):  # noqa: F405
    raise ImproperlyConfigured("BILLING_MODE=sandbox needs at least one provider webhook secret")
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if REGISTRATION_MODE != "invite":  # noqa: F405
    raise ImproperlyConfigured("REGISTRATION_MODE must be 'invite' in production (private beta)")
if BILLING_MODE != "disabled":  # noqa: F405
    raise ImproperlyConfigured("BILLING_MODE must be 'disabled' during the private beta")
