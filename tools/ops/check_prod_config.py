#!/usr/bin/env python3
"""Validate a deployment: (1) the production settings import with the given env, and (2) what an
outside client sees (TLS, HSTS, redirect, admin lock-down, invite-only, health, header spoofing).

    python tools/ops/check_prod_config.py --api https://api.example.com --web https://app.example.com \\
        [--env-file prod.env] [--ca-bundle ca.pem] [--expect-admin-blocked] [--probe-throttle]

Exit code 0 only if every check passes. Run it FROM OUTSIDE the admin allow-list for the admin check.
Never prints secret values. Needs `pip install httpx`.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import uuid
from pathlib import Path

import httpx

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def load_env(path: str | None) -> dict[str, str]:
    env = {}
    if path:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    return env


def check_settings(env_file: str | None, api_dir: str) -> None:
    env = {**os.environ, **load_env(env_file), "DJANGO_SETTINGS_MODULE": "config.settings.prod"}
    code = (
        "import django;django.setup();from django.conf import settings as s;"
        "assert not s.DEBUG;"
        "assert s.REGISTRATION_MODE=='invite';assert s.BILLING_MODE=='disabled';"
        "assert s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE and s.SECURE_SSL_REDIRECT;"
        "assert s.TRUSTED_PROXY_COUNT>=0;print('TPC=%d'%s.TRUSTED_PROXY_COUNT)"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=api_dir, env=env, capture_output=True, text=True)
    detail = r.stdout.strip() if r.returncode == 0 else r.stderr.strip().splitlines()[-1][:200]
    check("production settings load and enforce invite-only / billing disabled / secure cookies", r.returncode == 0, detail)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True)
    ap.add_argument("--web")
    ap.add_argument("--http-url", help="plain-http URL of the same host (default: derived when the API uses port 443)")
    ap.add_argument("--env-file")
    ap.add_argument("--api-dir", default=str(Path(__file__).resolve().parents[2] / "apps" / "api"))
    ap.add_argument("--ca-bundle", help="CA/cert to trust (e.g. a self-signed staging cert)")
    ap.add_argument("--expect-admin-blocked", action="store_true")
    ap.add_argument("--probe-throttle", action="store_true", help="sends ~8 failed logins from one IP")
    a = ap.parse_args()

    check_settings(a.env_file, a.api_dir)
    verify = a.ca_bundle or True
    api = a.api.rstrip("/")
    check("API url is https", api.startswith("https://"))

    with httpx.Client(verify=verify, timeout=10, follow_redirects=False) as c:
        # TLS + HSTS + health
        try:
            r = c.get(f"{api}/api/health/")
            check("TLS handshake with a trusted certificate", True)
            check("health endpoint reports ok", r.status_code == 200 and r.json().get("status") == "ok", r.text[:120])
            check("HSTS header present (>= 1 year)", "max-age=31536000" in r.headers.get("strict-transport-security", ""))
            check("nosniff + frame protection", r.headers.get("x-content-type-options") == "nosniff" and "DENY" in r.headers.get("x-frame-options", ""))
        except httpx.HTTPError as e:
            check("TLS handshake with a trusted certificate", False, type(e).__name__)
        # plain http must redirect to https (or be closed)
        http_url = a.http_url or (api.replace("https://", "http://") if api.count(":") == 1 else None)
        if http_url:
            try:
                h = c.get(http_url.rstrip("/") + "/api/health/")
                check("http redirects to https", h.status_code in (301, 308) and h.headers.get("location", "").startswith("https://"), str(h.status_code))
            except httpx.HTTPError:
                check("http redirects to https (or port closed)", True, "port closed")
        else:
            print("[INFO] http redirect not checked (pass --http-url)")
        # registration is invite-only
        try:
            m = c.get(f"{api}/api/auth/registration/").json().get("mode")
            check("registration mode is invite", m == "invite", str(m))
            tok = c.get(f"{api}/api/auth/csrf/").json()["csrfToken"]
            s = c.post(f"{api}/api/auth/signup/", json={"email": f"probe-{uuid.uuid4().hex[:8]}@example.com", "password": "Str0ng-probe-passphrase-1"}, headers={"X-CSRFToken": tok, "Referer": api + "/"})
            check("uninvited signup is refused by the server (403)", s.status_code == 403, str(s.status_code))
        except Exception as e:  # noqa: BLE001
            check("registration probes", False, type(e).__name__)
        # admin lock-down
        ar = c.get(f"{api}/admin/login/")
        blocked = ar.status_code in (401, 403, 404)
        if a.expect_admin_blocked:
            check("/admin/ is NOT reachable from this network (blocked at the proxy)", blocked, str(ar.status_code))
        else:
            print(f"[INFO] /admin/ answered {ar.status_code} from this network (run with --expect-admin-blocked from outside the allow-list)")
        # dev-only endpoint must not exist
        dv = c.post(f"{api}/api/dev/mock-completion/", json={})
        check("dev-only endpoint is not served", dv.status_code in (403, 404), str(dv.status_code))
        # X-Forwarded-For spoofing must not defeat the login throttle
        if a.probe_throttle:
            tok = c.get(f"{api}/api/auth/csrf/").json()["csrfToken"]
            codes = []
            for i in range(9):
                codes.append(c.post(f"{api}/api/auth/login/", json={"email": f"nobody{i}@example.com", "password": "wrong-wrong-1"}, headers={"X-CSRFToken": tok, "Referer": api + "/", "X-Forwarded-For": f"9.9.9.{i}"}).status_code)
            check("login throttle holds when X-Forwarded-For is spoofed (TRUSTED_PROXY_COUNT correct)", 429 in codes, str(codes))
        if a.web:
            w = c.get(a.web.rstrip("/") + "/login")
            check("web: security headers present", all(h in w.headers for h in ("x-frame-options", "x-content-type-options", "content-security-policy")), str(w.status_code))
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
