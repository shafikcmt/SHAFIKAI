from .base import *  # noqa: F403
from .base import env_bool, env_list

DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"  # noqa: S105
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    import base64
    import hashlib

    # Dev-only derived key so BYOK works without setup. Prod requires a real key.
    FIELD_ENCRYPTION_KEY = base64.urlsafe_b64encode(
        hashlib.sha256(SECRET_KEY.encode()).digest()
    ).decode()

BILLING_MOCK_PROVIDER = env_bool("BILLING_MOCK_PROVIDER", True)  # noqa: F405
BILLING_MOCK_WEBHOOK_SECRET = BILLING_MOCK_WEBHOOK_SECRET or "dev-only-mock-webhook-secret"  # noqa: F405

TELEGRAM_MODE = os.environ.get("TELEGRAM_MODE", "mock")  # noqa: F405
TELEGRAM_WEBHOOK_SECRET = TELEGRAM_WEBHOOK_SECRET or "dev-only-telegram-secret"  # noqa: F405
TELEGRAM_BOT_USERNAME = TELEGRAM_BOT_USERNAME or "dev_bot"  # noqa: F405

# Local dev/e2e convenience only. Production refuses anything but "invite".
REGISTRATION_MODE = os.environ.get("REGISTRATION_MODE", "open")  # noqa: F405
