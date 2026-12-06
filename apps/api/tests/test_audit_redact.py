from audit.services import redact


def test_redacts_sensitive_keys_recursively():
    out = redact({"email": "a@b.c", "password": "x", "nested": {"api_key": "k", "ok": 1}})
    assert out == {
        "email": "a@b.c",
        "password": "[redacted]",
        "nested": {"api_key": "[redacted]", "ok": 1},
    }
