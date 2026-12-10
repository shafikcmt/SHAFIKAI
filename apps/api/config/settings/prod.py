"""Production settings. Fail closed: refuse to start when a required secret is missing."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import FIELD_ENCRYPTION_KEY, FREELLMAPI_ENABLED, SECRET_KEY, env

DEBUG = False

_missing = [
    name
    for name, value in {
        "DJANGO_SECRET_KEY": SECRET_KEY,
        "DATABASE_URL": env("DATABASE_URL"),
        "FIELD_ENCRYPTION_KEY": FIELD_ENCRYPTION_KEY,
    }.items()
    if not value
]
if _missing:
    raise ImproperlyConfigured(f"Missing required settings in production: {', '.join(_missing)}")
if FREELLMAPI_ENABLED:
    raise ImproperlyConfigured("FREELLMAPI_ENABLED must be false in production.")

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_CONTENT_TYPE_NOSNIFF = True
