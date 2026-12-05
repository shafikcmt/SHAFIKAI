import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

GOOD = {
    "DJANGO_SECRET_KEY": "x" * 50,
    "DATABASE_URL": "postgres://u:p@h:5432/d",
    "FIELD_ENCRYPTION_KEY": "k",
    "DJANGO_ALLOWED_HOSTS": "example.com",
}


def _load(monkeypatch, **overrides):
    for k in GOOD:
        monkeypatch.delenv(k, raising=False)
    for k, v in {**GOOD, **overrides}.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)
    sys.modules.pop("config.settings.prod", None)
    return importlib.import_module("config.settings.prod")


def test_prod_loads_with_all_secrets(monkeypatch):
    mod = _load(monkeypatch)
    assert mod.DEBUG is False and mod.SESSION_COOKIE_SECURE is True


@pytest.mark.parametrize("missing", list(GOOD))
def test_prod_fails_closed_when_missing(monkeypatch, missing):
    with pytest.raises(ImproperlyConfigured):
        _load(monkeypatch, **{missing: None})


def test_prod_rejects_placeholder_secret(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _load(monkeypatch, DJANGO_SECRET_KEY="change-me-dev-only" + "x" * 30)


def test_prod_rejects_freellmapi(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _load(monkeypatch, FREELLMAPI_ENABLED="true")
