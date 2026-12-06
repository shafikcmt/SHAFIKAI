"""pg_restore_verify.sh DROPs its target database: its safety guards and connection handling are tested here
with stub psql/age binaries (no PostgreSQL needed)."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "tools" / "ops" / "pg_restore_verify.sh"
pytestmark = pytest.mark.skipif(
    not shutil.which("jq") or not shutil.which("bash"), reason="needs bash + jq"
)


@pytest.fixture()
def sandbox(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "calls.log"
    for name in ("psql", "age", "pg_restore"):
        f = bindir / name
        f.write_text(
            f'#!/bin/sh\necho "{name} $*" >> "{log}"\n'
            + ("exit 1\n" if name == "age" else "exit 0\n")
        )
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    enc = tmp_path / "b.dump.age"
    enc.write_bytes(b"not a real backup")
    man = tmp_path / "m.json"
    man.write_text(
        json.dumps({"sha256": hashlib.sha256(enc.read_bytes()).hexdigest(), "row_counts": {}})
    )

    def run(target, url, extra_env=None):
        env = {
            "PATH": f"{bindir}:{os.environ['PATH']}",
            "DATABASE_URL": url,
            "AGE_IDENTITY": "/nonexistent",
            "FIELD_ENCRYPTION_KEY": "k",
            **(extra_env or {}),
        }
        r = subprocess.run(
            ["bash", str(SCRIPT), str(enc), str(man), target],
            env=env,
            capture_output=True,
            text=True,
        )
        return r, (log.read_text() if log.exists() else "")

    return run


def test_refuses_the_database_named_in_database_url(sandbox):
    r, calls = sandbox("live", "postgres://u:pw@h:5432/live")
    assert r.returncode == 2 and "refusing" in r.stderr and calls == ""


def test_refuses_the_source_database_even_when_the_url_has_a_query_string(sandbox):
    r, calls = sandbox("live", "postgres://u:pw@h:5432/live?sslmode=require")
    assert r.returncode == 2 and "refusing" in r.stderr and calls == ""


@pytest.mark.parametrize("name", ["a;b", 'x"y', "a b", "../x", "a-b"])
def test_refuses_unsafe_target_names(sandbox, name):
    r, calls = sandbox(name, "postgres://u:pw@h:5432/live")
    assert r.returncode == 2 and calls == ""


def test_requires_a_target_name(sandbox):
    r, calls = sandbox("", "postgres://u:pw@h:5432/live")
    assert r.returncode != 0 and calls == ""


def test_requires_database_url(sandbox):
    r, calls = sandbox("restore_check", "")
    assert r.returncode != 0 and calls == ""


def test_keeps_sslmode_on_every_connection_and_never_echoes_the_password(sandbox):
    r, calls = sandbox("restore_check", "postgres://u:s3cretpw@h:5432/live?sslmode=require")
    assert (
        r.returncode == 1 and "decrypt/restore failed" in r.stderr
    )  # the stub age fails: we only inspect arguments
    assert (
        "postgres://u:s3cretpw@h:5432/postgres?sslmode=require" in calls
    )  # drop/create runs on the maintenance db
    assert "restore_check" in calls and "/live" not in calls  # never connects to the source db
    assert "s3cretpw" not in r.stdout + r.stderr


def test_checksum_mismatch_fails_before_any_database_call(sandbox, tmp_path):
    (tmp_path / "b.dump.age").write_bytes(b"tampered")
    r, calls = sandbox("restore_check", "postgres://u:pw@h:5432/live")
    assert r.returncode == 1 and "checksum mismatch" in r.stderr and calls == ""
