import importlib
import subprocess
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured


def test_prod_fails_closed_without_secrets(monkeypatch):
    for name in ("DJANGO_SECRET_KEY", "FIELD_ENCRYPTION_KEY", "DJANGO_ALLOWED_HOSTS"):
        monkeypatch.delenv(name, raising=False)
    sys.modules.pop("config.settings.prod", None)
    with pytest.raises(ImproperlyConfigured):
        importlib.import_module("config.settings.prod")


PROD_ENV = {
    "DJANGO_SECRET_KEY": "x" * 60,
    "DATABASE_URL": "postgres://u:p@h/d",
    "FIELD_ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
    "DJANGO_ALLOWED_HOSTS": "api.example.com",
    "WEB_ORIGIN": "https://app.example.com",
    "CSRF_TRUSTED_ORIGINS": "https://app.example.com",
    "TRUSTED_PROXY_COUNT": "1",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "REGISTRATION_MODE": "invite",
    "PATH": "",
}


def _import_prod(**override):
    env = {**PROD_ENV, **override}
    env = {k: v for k, v in env.items() if v is not None}
    return subprocess.run(
        [sys.executable, "-c", "import config.settings.prod"],
        capture_output=True,
        text=True,
        env=env,
    )


def test_prod_baseline_env_is_accepted():
    r = _import_prod()
    assert r.returncode == 0, r.stderr[-500:]


@pytest.mark.parametrize(
    "override,needle",
    [
        ({"DJANGO_SECRET_KEY": "short"}, "SECRET_KEY"),
        ({"DJANGO_SECRET_KEY": "django-insecure-" + "x" * 60}, "SECRET_KEY"),
        ({"FIELD_ENCRYPTION_KEY": "not-a-fernet-key"}, "Fernet"),
        ({"WEB_ORIGIN": "http://app.example.com"}, "WEB_ORIGIN"),
        ({"WEB_ORIGIN": None}, "WEB_ORIGIN"),
        ({"CSRF_TRUSTED_ORIGINS": "http://app.example.com"}, "CSRF_TRUSTED_ORIGINS"),
        ({"DJANGO_ALLOWED_HOSTS": "*"}, "ALLOWED_HOSTS"),
        ({"TRUSTED_PROXY_COUNT": None}, "TRUSTED_PROXY_COUNT"),
        ({"BILLING_MODE": "live"}, "BILLING_MODE"),
        (
            {"BILLING_MODE": "sandbox", "PADDLE_WEBHOOK_SECRET": "x"},
            "BILLING_MODE must be 'disabled'",
        ),
        ({"REGISTRATION_MODE": "open"}, "REGISTRATION_MODE"),
        ({"REGISTRATION_MODE": None}, "REGISTRATION_MODE"),
        ({"BILLING_MOCK_PROVIDER": "true"}, "BILLING_MOCK_PROVIDER"),
        ({"FREELLMAPI_ENABLED": "true"}, "FREELLMAPI_ENABLED"),
    ],
)
def test_prod_refuses_unsafe_configuration(override, needle):
    r = _import_prod(**override)
    assert r.returncode != 0 and needle in r.stderr, r.stderr[-400:]
