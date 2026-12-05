"""Production settings. Fail closed: refuse to start if required config is missing."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import database_from_env, env_bool, env_list

REQUIRED = ["DJANGO_SECRET_KEY", "DATABASE_URL", "FIELD_ENCRYPTION_KEY", "DJANGO_ALLOWED_HOSTS"]
_missing = [name for name in REQUIRED if not os.environ.get(name, "").strip()]
if _missing:
    raise ImproperlyConfigured(f"Missing required environment variables: {', '.join(_missing)}")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
if SECRET_KEY.startswith(("change-me", "dev-only")) or len(SECRET_KEY) < 32:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is a placeholder or too short")
FIELD_ENCRYPTION_KEY = os.environ["FIELD_ENCRYPTION_KEY"]

if env_bool("FREELLMAPI_ENABLED", False):
    raise ImproperlyConfigured("FREELLMAPI_ENABLED must be false in production")

DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")
DATABASES = {"default": database_from_env()}

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
