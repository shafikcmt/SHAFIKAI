"""The staging preflight validates configuration only and must never leak secret values."""

import importlib.util
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

_spec = importlib.util.spec_from_file_location(
    "staging_preflight",
    Path(__file__).resolve().parents[3] / "tools" / "ops" / "staging_preflight.py",
)
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)

KEY = Fernet.generate_key().decode()
SECRET = "S3cr3t-do-not-print-" + "x" * 40


def have(_name):
    return "/usr/bin/x"


def ok_all(results):
    return all(ok for _, ok, _ in results)


PROD = {
    "DJANGO_SECRET_KEY": SECRET,
    "DATABASE_URL": "postgres://u:dbpassword123@db/x",
    "FIELD_ENCRYPTION_KEY": KEY,
    "DJANGO_ALLOWED_HOSTS": "api.example.com",
    "WEB_ORIGIN": "https://app.example.com",
    "CSRF_TRUSTED_ORIGINS": "https://app.example.com",
    "REGISTRATION_MODE": "invite",
    "TRUSTED_PROXY_COUNT": "1",
}


def test_prod_ok_and_each_unsafe_value_fails():
    assert ok_all(pf.check_prod(PROD, have, None)[:-1])
    for patch in (
        {"REGISTRATION_MODE": "open"},
        {"BILLING_MODE": "sandbox"},
        {"BILLING_MOCK_PROVIDER": "true"},
        {"DJANGO_SECRET_KEY": "django-insecure-" + "a" * 50},
        {"FIELD_ENCRYPTION_KEY": "not-a-key"},
        {"DJANGO_ALLOWED_HOSTS": "*"},
        {"WEB_ORIGIN": "http://app.example.com"},
        {"CSRF_TRUSTED_ORIGINS": "http://a.example.com"},
        {"TRUSTED_PROXY_COUNT": "one"},
        {"TRUSTED_PROXY_COUNT": ""},
    ):
        assert not ok_all(pf.check_prod({**PROD, **patch}, have, None)[:-1]), patch


def test_llm_requires_explicit_opt_in_key_and_litellm():
    env = {"AI_ALLOW_LIVE_CALLS": "true", "VERIFY_LLM_API_KEY": "sk-ant-" + "a" * 20}
    assert ok_all(pf.check_llm(env, have, lambda m: True))
    assert not ok_all(pf.check_llm({**env, "AI_ALLOW_LIVE_CALLS": "false"}, have, lambda m: True))
    assert not ok_all(
        pf.check_llm({**env, "VERIFY_LLM_API_KEY": "sk-openai-1"}, have, lambda m: True)
    )
    assert not ok_all(pf.check_llm(env, have, lambda m: False))
    assert not ok_all(pf.check_llm({}, have, lambda m: True))


def test_smtp_rejects_console_backend_and_missing_credentials():
    env = {
        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "EMAIL_HOST": "smtp.example.com",
        "EMAIL_HOST_USER": "u",
        "EMAIL_HOST_PASSWORD": "p",
        "DEFAULT_FROM_EMAIL": "Shafik <no-reply@example.com>",
    }
    assert ok_all(pf.check_smtp(env, have, None))
    assert not ok_all(
        pf.check_smtp(
            {**env, "EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend"}, have, None
        )
    )
    assert not ok_all(pf.check_smtp({**env, "EMAIL_HOST_PASSWORD": ""}, have, None))
    assert not ok_all(pf.check_smtp({**env, "DEFAULT_FROM_EMAIL": "noreply@localhost"}, have, None))
    assert not ok_all(pf.check_smtp({**env, "EMAIL_USE_SSL": "false"}, have, None))


def test_backup_host_must_not_hold_the_private_identity():
    env = {
        "DATABASE_URL": "postgres://x",
        "BACKUP_AGE_RECIPIENT": "age1abc",
        "BACKUP_UPLOAD_CMD": "rclone copyto {file} r:b/",
        "BACKUP_HEARTBEAT_URL": "https://hc.example/ping",
    }
    assert ok_all(pf.check_backup(env, have, None))
    assert not ok_all(pf.check_backup({**env, "AGE_IDENTITY": "/root/key.txt"}, have, None))
    assert not ok_all(
        pf.check_backup({**env, "BACKUP_AGE_RECIPIENT": "AGE-SECRET-KEY-1ABC"}, have, None)
    )
    assert not ok_all(
        pf.check_backup({**env, "BACKUP_UPLOAD_CMD": "rclone copyto $1 r:b/"}, have, None)
    )
    assert not ok_all(pf.check_backup(env, lambda n: None, None))


def test_sentry_and_uptime():
    env = {
        "SENTRY_DSN": "https://abc@o1.ingest.sentry.io/123",
        "SENTRY_ENVIRONMENT": "staging",
        "HEALTH_REQUIRE_WORKER": "true",
        "UPTIME_API_URL": "https://api.example.com",
    }
    assert ok_all(pf.check_sentry(env, have, None))
    assert not ok_all(pf.check_sentry({**env, "SENTRY_DSN": ""}, have, None))
    assert not ok_all(pf.check_sentry({**env, "HEALTH_REQUIRE_WORKER": ""}, have, None))
    assert not ok_all(
        pf.check_sentry({**env, "UPTIME_API_URL": "http://api.example.com"}, have, None)
    )


def test_restore_checks_identity_file_and_permissions(tmp_path):
    ident = tmp_path / "age.txt"
    ident.write_text("# created\nAGE-SECRET-KEY-1FAKEFORTEST\n")
    ident.chmod(0o600)
    env = {"DATABASE_URL": "postgres://x", "AGE_IDENTITY": str(ident), "FIELD_ENCRYPTION_KEY": KEY}
    assert ok_all(pf.check_restore(env, have, None))
    ident.chmod(0o644)
    assert not ok_all(pf.check_restore(env, have, None))
    assert not ok_all(pf.check_restore({**env, "AGE_IDENTITY": str(tmp_path / "nope")}, have, None))
    assert not ok_all(pf.check_restore({**env, "FIELD_ENCRYPTION_KEY": "bad"}, have, None))


def test_output_never_contains_secret_values(tmp_path, capsys):
    ident = tmp_path / "age.txt"
    ident.write_text("AGE-SECRET-KEY-1SUPERSECRETIDENTITY\n")
    ident.chmod(0o600)
    envfile = tmp_path / "s.env"
    lines = {
        **PROD,
        "AGE_IDENTITY": str(ident),
        "VERIFY_LLM_API_KEY": "sk-ant-THEKEYVALUE12345",
        "EMAIL_HOST_PASSWORD": "smtp-password-VALUE",
        "SENTRY_DSN": "https://publickeyVALUE@o1.ingest.sentry.io/1",
        "BACKUP_AGE_RECIPIENT": "age1publicVALUE",
    }
    envfile.write_text("\n".join(f"{k}={v}" for k, v in lines.items()))
    pf.main(["--env-file", str(envfile)])
    out = capsys.readouterr().out
    for secret in (
        SECRET,
        KEY,
        "dbpassword123",
        "THEKEYVALUE",
        "smtp-password-VALUE",
        "publickeyVALUE",
        "SUPERSECRETIDENTITY",
    ):
        assert secret not in out, secret
    assert "NOT verification" in out and "live verification is still required" in out
    assert pf.fingerprint(KEY) in out and KEY not in out


def test_all_pass_still_reports_evidence_required_and_unknown_check_fails(tmp_path, capsys):
    assert pf.main(["--check", "nonsense"]) == 2
    assert pf.main(["--env-file", str(tmp_path / "missing.env")]) == 2
    capsys.readouterr()
    rc = pf.main(["--check", "smtp", "--env-file", "/dev/null"])
    assert rc == 1  # nothing configured -> fails safely
    assert "evidence still required" in capsys.readouterr().out


@pytest.mark.parametrize("name", list(pf.CHECKS))
def test_every_check_ends_with_the_live_verification_reminder(name):
    results = pf.run([name], {}, which=lambda n: None, importable=lambda m: False)[name]
    assert results[-1][0] == "live verification is still required"
