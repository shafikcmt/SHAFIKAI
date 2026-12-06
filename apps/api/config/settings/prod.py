"""Production settings. Fail closed: refuse to start if required secrets are missing."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env_bool, env_list

_REQUIRED = ("DJANGO_SECRET_KEY", "DATABASE_URL", "FIELD_ENCRYPTION_KEY", "DJANGO_ALLOWED_HOSTS")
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
