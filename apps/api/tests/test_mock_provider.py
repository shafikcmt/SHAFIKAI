import pytest
from django.test import override_settings

from ai_gateway.base import CompletionRequest
from ai_gateway.providers.mock import MockProvider
from ai_gateway.services import get_provider


def test_deterministic_output_and_tokens():
    req = CompletionRequest(model="mock-1", prompt="hello world from shafik")
    a, b = MockProvider().complete(req), MockProvider().complete(req)
    assert a == b
    assert a.input_tokens == 4 and a.output_tokens > 0 and a.provider == "mock"


def test_different_input_differs():
    p = MockProvider()
    assert (
        p.complete(CompletionRequest("m", "a")).text != p.complete(CompletionRequest("m", "b")).text
    )


def test_unknown_provider_rejected():
    with pytest.raises(ValueError):
        get_provider("litellm")


@override_settings(DEBUG=True)
def test_dev_endpoint(client):
    r = client.post(
        "/api/dev/mock-completion/", {"prompt": "hi there"}, content_type="application/json"
    )
    assert r.status_code == 200
    assert r.json()["provider"] == "mock"


@override_settings(DEBUG=False)
def test_dev_endpoint_hidden_when_not_debug(client):
    assert client.post("/api/dev/mock-completion/", {"prompt": "x"}).status_code == 404
