import pytest
from django.test import Client

from ai_gateway.base import CompletionRequest
from ai_gateway.mock import MockProvider


def test_deterministic_output_and_tokens():
    p = MockProvider()
    a = p.complete(CompletionRequest(prompt="hello brave new world"))
    b = p.complete(CompletionRequest(prompt="hello brave new world"))
    assert a == b
    assert a.input_tokens == 4
    assert a.output_tokens > a.input_tokens
    assert a.provider == "mock"


def test_different_input_different_output():
    p = MockProvider()
    assert (
        p.complete(CompletionRequest(prompt="a")).text
        != p.complete(CompletionRequest(prompt="b")).text
    )


def test_dev_endpoint_absent_when_not_debug(client):
    # test settings run with DEBUG=False, so the route must not exist
    assert client.post("/api/dev/mock-completion/", {"prompt": "x"}).status_code == 404


@pytest.mark.urls("tests.debug_urls")
def test_dev_endpoint_when_debug():
    res = Client().post(
        "/api/dev/mock-completion/", {"prompt": "hi there"}, content_type="application/json"
    )
    assert res.status_code == 200
    body = res.json()
    assert body["provider"] == "mock" and body["input_tokens"] == 2


@pytest.mark.urls("tests.debug_urls")
def test_dev_endpoint_validates():
    res = Client().post("/api/dev/mock-completion/", {}, content_type="application/json")
    assert res.status_code == 400
