#!/usr/bin/env python3
"""Staging PREFLIGHT: is the configuration ready for each of the six verification conditions?

    python tools/ops/staging_preflight.py [--env-file staging.env] [--check llm,smtp,prod,backup,sentry,restore|all]

This validates CONFIGURATION ONLY. It makes no network calls and talks to no live service, so a PASS here is
NOT evidence that a condition is verified: only the live commands in docs/release/STAGING_VERIFICATION_RUNBOOK.md
(recorded in docs/release/STAGING_EVIDENCE_LOG.md) are. Secret values are never printed: only names, lengths of
nothing, and booleans. The one derived value shown is an 8-hex SHA-256 fingerprint of FIELD_ENCRYPTION_KEY so an
operator can confirm two key stores hold the same key without revealing it.

Exit code 0 only if every selected check passes.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

Env = dict[str, str]
Result = tuple[str, bool, str]  # (what was checked, ok, non-secret detail)

PROD_REQUIRED = (
    "DJANGO_SECRET_KEY",
    "DATABASE_URL",
    "FIELD_ENCRYPTION_KEY",
    "DJANGO_ALLOWED_HOSTS",
    "WEB_ORIGIN",
    "CSRF_TRUSTED_ORIGINS",
    "REGISTRATION_MODE",
    "TRUSTED_PROXY_COUNT",
)


def load_env_file(path: str | None) -> Env:
    env: Env = {}
    if path:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    return env


def _set(env: Env, name: str) -> bool:
    return bool(env.get(name, "").strip())


def _present(env: Env, names: tuple[str, ...]) -> Result:
    missing = [n for n in names if not _set(env, n)]
    return ("required variables set", not missing, "missing: " + ", ".join(missing) if missing else "all set")


def _is_fernet(value: str) -> bool:
    try:
        from cryptography.fernet import Fernet

        Fernet(value.encode())
        return True
    except Exception:  # noqa: BLE001 - any failure means "not a valid key"; never echo the value
        return False


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:8]


def _tools(which: Callable[[str], str | None], names: tuple[str, ...]) -> Result:
    missing = [n for n in names if not which(n)]
    return ("required tools installed", not missing, "missing: " + ", ".join(missing) if missing else ", ".join(names))


def _https_url(env: Env, name: str) -> Result:
    u = urlparse(env.get(name, ""))
    return (f"{name} is an https URL", u.scheme == "https" and bool(u.netloc), "")


def check_llm(env: Env, which, importable) -> list[Result]:
    key = env.get("VERIFY_LLM_API_KEY", "")
    return [
        ("AI_ALLOW_LIVE_CALLS=true for this one run", env.get("AI_ALLOW_LIVE_CALLS", "").lower() in ("1", "true", "yes"), ""),
        ("VERIFY_LLM_API_KEY set (use a dedicated low-limit test key)", bool(key), ""),
        ("key looks like an Anthropic key (sk-ant- prefix)", key.startswith("sk-ant-"), "" if key else "no key"),
        ("litellm installed (pip install -r apps/api/requirements-live.txt)", importable("litellm"), ""),
        ("live verification is still required", True, "run: manage.py verify_live_llm --model claude-fast"),
    ]


def check_smtp(env: Env, which, importable) -> list[Result]:
    backend = env.get("EMAIL_BACKEND", "")
    port = env.get("EMAIL_PORT", "465")
    return [
        ("EMAIL_BACKEND is the SMTP backend", backend.endswith("smtp.EmailBackend"), backend.rsplit(".", 2)[-2] if backend else "unset"),
        _present(env, ("EMAIL_HOST", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "DEFAULT_FROM_EMAIL")),
        ("EMAIL_PORT is a valid port", port.isdigit() and 0 < int(port) < 65536, ""),
        (
            "transport encryption enabled (EMAIL_USE_SSL or EMAIL_USE_TLS)",
            env.get("EMAIL_USE_SSL", "true").lower() in ("1", "true", "yes")
            or env.get("EMAIL_USE_TLS", "").lower() in ("1", "true", "yes"),
            "",
        ),
        (
            "DEFAULT_FROM_EMAIL is a real sender domain (not localhost)",
            "@" in env.get("DEFAULT_FROM_EMAIL", "") and "localhost" not in env.get("DEFAULT_FROM_EMAIL", ""),
            "",
        ),
        ("live verification is still required", True, "run: manage.py send_test_email <inbox>; check SPF/DKIM/DMARC"),
    ]


def check_prod(env: Env, which, importable) -> list[Result]:
    hosts = [h.strip() for h in env.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
    tpc = env.get("TRUSTED_PROXY_COUNT", "")
    csrf = [o.strip() for o in env.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
    return [
        _present(env, PROD_REQUIRED),
        ("REGISTRATION_MODE is invite (private beta)", env.get("REGISTRATION_MODE") == "invite", ""),
        ("BILLING_MODE is disabled", env.get("BILLING_MODE", "disabled") == "disabled", ""),
        ("BILLING_MOCK_PROVIDER is not enabled", env.get("BILLING_MOCK_PROVIDER", "false").lower() not in ("1", "true", "yes"), ""),
        ("DJANGO_SECRET_KEY is long and not a dev value", len(env.get("DJANGO_SECRET_KEY", "")) >= 50 and "insecure" not in env.get("DJANGO_SECRET_KEY", "") and "dev-only" not in env.get("DJANGO_SECRET_KEY", ""), ""),
        ("FIELD_ENCRYPTION_KEY is a valid Fernet key", _is_fernet(env.get("FIELD_ENCRYPTION_KEY", "")), ""),
        ("DJANGO_ALLOWED_HOSTS has no wildcard", bool(hosts) and not any("*" in h for h in hosts), ""),
        _https_url(env, "WEB_ORIGIN"),
        ("CSRF_TRUSTED_ORIGINS are all https", bool(csrf) and all(o.startswith("https://") for o in csrf), ""),
        ("TRUSTED_PROXY_COUNT is an integer >= 0", tpc.isdigit(), "must equal the REAL number of proxies in front of the API"),
        ("live verification is still required", True, "run: check_prod_config.py (see runbook); proxy count/admin rules need the real host"),
    ]


def check_backup(env: Env, which, importable) -> list[Result]:
    rec = env.get("BACKUP_AGE_RECIPIENT", "")
    cmd = env.get("BACKUP_UPLOAD_CMD", "")
    return [
        _present(env, ("DATABASE_URL", "BACKUP_AGE_RECIPIENT", "BACKUP_UPLOAD_CMD")),
        ("BACKUP_AGE_RECIPIENT is an age PUBLIC key (age1...)", rec.startswith("age1"), ""),
        ("no age PRIVATE identity on the backup host (AGE_IDENTITY unset)", not _set(env, "AGE_IDENTITY"), "the identity must live elsewhere"),
        ("FIELD_ENCRYPTION_KEY not needed on the backup job", True, "it must NOT be stored with the backups"),
        ("BACKUP_UPLOAD_CMD contains the {file} placeholder", "{file}" in cmd, ""),
        ("dead-man's-switch configured (BACKUP_HEARTBEAT_URL)", _set(env, "BACKUP_HEARTBEAT_URL"), "so a MISSED backup alerts"),
        _tools(which, ("age", "pg_dump", "psql", "sha256sum")),
        ("live verification is still required", True, "run: pg_backup.sh and confirm the object exists OFF-HOST"),
    ]


def check_sentry(env: Env, which, importable) -> list[Result]:
    dsn = urlparse(env.get("SENTRY_DSN", ""))
    return [
        ("SENTRY_DSN is an https DSN with a project id", dsn.scheme == "https" and bool(dsn.username) and dsn.path.strip("/").isdigit(), ""),
        ("SENTRY_ENVIRONMENT set", _set(env, "SENTRY_ENVIRONMENT"), ""),
        ("HEALTH_REQUIRE_WORKER=true (health fails if the worker/beat stops)", env.get("HEALTH_REQUIRE_WORKER", "").lower() in ("1", "true", "yes"), ""),
        ("UPTIME_API_URL (GitHub repo variable) given as https", urlparse(env.get("UPTIME_API_URL", "")).scheme == "https", "set it under Settings > Variables > Actions"),
        ("live verification is still required", True, "needs a deliberate error + the uptime workflow after the owner-approved merge"),
    ]


def check_restore(env: Env, which, importable) -> list[Result]:
    ident = env.get("AGE_IDENTITY", "")
    key = env.get("FIELD_ENCRYPTION_KEY", "")
    out: list[Result] = [_present(env, ("DATABASE_URL", "AGE_IDENTITY", "FIELD_ENCRYPTION_KEY"))]
    p = Path(ident) if ident else None
    if p and p.is_file():
        head = p.read_text(errors="ignore")
        out.append(("AGE_IDENTITY file contains an age identity", "AGE-SECRET-KEY-" in head, ""))
        mode = stat.S_IMODE(p.stat().st_mode)
        out.append(("AGE_IDENTITY file is not group/world accessible", mode & 0o077 == 0, oct(mode)))
    else:
        out.append(("AGE_IDENTITY points to an existing file", False, ""))
    out.append(("FIELD_ENCRYPTION_KEY is a valid Fernet key", _is_fernet(key), ""))
    if key:
        out.append(("FIELD_ENCRYPTION_KEY fingerprint (compare with the separate key store)", True, fingerprint(key)))
    out.append(_tools(which, ("age", "pg_restore", "psql", "jq", "sha256sum")))
    out.append(("live verification is still required", True, "run: pg_restore_verify.sh <backup.dump.age> <manifest.json> <new_db>"))
    return out


CHECKS = {
    "llm": ("1 Anthropic inference", check_llm),
    "smtp": ("2 SMTP delivery", check_smtp),
    "prod": ("3 TLS / proxy / admin (configuration)", check_prod),
    "backup": ("4 Off-host encrypted backup", check_backup),
    "sentry": ("5 Sentry + uptime", check_sentry),
    "restore": ("6 Staging restore with the separate key", check_restore),
}


def run(selected: list[str], env: Env, which=shutil.which, importable=None) -> dict[str, list[Result]]:
    if importable is None:
        import importlib.util

        importable = lambda m: importlib.util.find_spec(m) is not None  # noqa: E731
    return {name: CHECKS[name][1](env, which, importable) for name in selected}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env-file")
    ap.add_argument("--check", default="all", help="comma list of: " + ",".join(CHECKS) + " (default all)")
    a = ap.parse_args(argv)
    selected = list(CHECKS) if a.check == "all" else [c.strip() for c in a.check.split(",")]
    unknown = [c for c in selected if c not in CHECKS]
    if unknown:
        print(f"unknown check(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    try:
        env = {**os.environ, **load_env_file(a.env_file)}
    except OSError as exc:
        print(f"cannot read env file: {type(exc).__name__}", file=sys.stderr)
        return 2
    print("STAGING PREFLIGHT - configuration only. No live service was contacted; this is NOT verification.\n")
    failed = 0
    for name, results in run(selected, env).items():
        print(f"== {CHECKS[name][0]}")
        for what, ok, detail in results:
            failed += not ok
            print(f"  [{'ok' if ok else 'MISSING/INVALID'}] {what}" + (f" - {detail}" if detail else ""))
    print(f"\n{'CONFIGURATION READY' if not failed else f'{failed} configuration problem(s)'} (evidence still required per the runbook)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
