import os

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = "test-only-key"  # noqa: S105
ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
AI_DEFAULT_PROVIDER = "mock"
AI_ALLOW_LIVE_CALLS = False
if os.environ.get("TEST_USE_SQLITE") == "1":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}  # noqa: F405
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
FIELD_ENCRYPTION_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="  # test only
BILLING_MODE = "sandbox"
BILLING_MOCK_PROVIDER = True
BILLING_MOCK_WEBHOOK_SECRET = "test-mock-webhook-secret"
SSLCOMMERZ_STORE_ID = "teststore"
SSLCOMMERZ_STORE_PASSWORD = "teststore@ssl"
PADDLE_WEBHOOK_SECRET = "test-paddle-secret"
PADDLE_API_KEY = "test-paddle-key"
PADDLE_PRICE_IDS = {"starter": "pri_starter", "pro": "pri_pro"}
TELEGRAM_MODE = "mock"
TELEGRAM_WEBHOOK_SECRET = "test-telegram-secret"
TELEGRAM_BOT_USERNAME = "test_bot"
REGISTRATION_MODE = "open"  # existing tests sign up freely; invite tests override this
