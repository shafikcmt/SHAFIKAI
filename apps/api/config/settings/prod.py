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
