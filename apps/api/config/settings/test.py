import os

from .base import *  # noqa: F403
from .base import database_from_env

DEBUG = False
SECRET_KEY = "test-only-insecure-key"  # noqa: S105
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {
    "default": database_from_env("postgres://shafik_ai:change-me-dev-only@localhost:5432/shafik_ai")
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
AI_DEFAULT_PROVIDER = "mock"
AI_ALLOW_LIVE_CALLS = False
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
