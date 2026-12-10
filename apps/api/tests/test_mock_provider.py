from ai_gateway.providers import CompletionRequest, Message, MockProvider


def _req(text: str, model: str = "mock-small") -> CompletionRequest:
    return CompletionRequest(model=model, messages=(Message(role="user", content=text),))


def test_same_input_same_output() -> None:
    p = MockProvider()
    a = p.complete(_req("Summarize my inbox"))
    b = p.complete(_req("Summarize my inbox"))
    assert a == b
    assert a.input_tokens == 3
    assert a.output_tokens > 0
    assert a.provider == "mock"


def test_different_input_different_output() -> None:
    p = MockProvider()
    assert p.complete(_req("one")).content != p.complete(_req("two")).content
    assert p.complete(_req("one")).content != p.complete(_req("one", model="other")).content


def test_bangla_text_is_handled() -> None:
    result = MockProvider().complete(_req("আমার ইনবক্স সারাংশ দাও"))
    assert "আমার" in result.content
    assert result.input_tokens == 4
