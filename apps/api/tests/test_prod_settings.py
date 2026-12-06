import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured


def test_prod_fails_closed_without_secrets(monkeypatch):
    for name in ("DJANGO_SECRET_KEY", "FIELD_ENCRYPTION_KEY", "DJANGO_ALLOWED_HOSTS"):
        monkeypatch.delenv(name, raising=False)
    sys.modules.pop("config.settings.prod", None)
    with pytest.raises(ImproperlyConfigured):
        importlib.import_module("config.settings.prod")
