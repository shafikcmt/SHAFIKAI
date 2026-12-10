from .base import *  # noqa: F403
from .base import CSRF_TRUSTED_ORIGINS, SECRET_KEY, env_bool

DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = SECRET_KEY or "dev-only-insecure-key"  # noqa: S105 - dev settings only
# The web app proxies /api to Django, so the browser's Origin is the web origin.
CSRF_TRUSTED_ORIGINS = CSRF_TRUSTED_ORIGINS or ["http://localhost:3000", "http://127.0.0.1:3000"]
