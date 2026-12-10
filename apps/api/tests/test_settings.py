import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured


def test_prod_settings_fail_closed_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DJANGO_SECRET_KEY", "DATABASE_URL", "FIELD_ENCRYPTION_KEY"):
        monkeypatch.delenv(name, raising=False)
    sys.modules.pop("config.settings.prod", None)
    sys.modules.pop("config.settings.base", None)
    try:
        with pytest.raises(ImproperlyConfigured):
            importlib.import_module("config.settings.prod")
    finally:
        sys.modules.pop("config.settings.prod", None)
        sys.modules.pop("config.settings.base", None)


def test_mock_completion_not_routed_when_debug_off(client) -> None:  # noqa: ANN001
    assert client.post("/api/dev/mock-completion/", {"prompt": "hi"}).status_code == 404
