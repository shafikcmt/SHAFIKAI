# Backup and restore runbook + drill result

## What must be backed up
| Asset | Backup | Notes |
|---|---|---|
| PostgreSQL (all business data, pgvector memories, audit) | `pg_dump -Fc` nightly **+ WAL archiving/PITR on the managed host** (not exercised here) | Store off-host, encrypted, with retention (e.g. 30 days) |
| `FIELD_ENCRYPTION_KEY` | Separate secret store/password manager, **not** in the DB backup | Without it every BYOK key in a restored DB is permanently unreadable (verified below) |
| `DJANGO_SECRET_KEY` | Same | Needed to keep sessions valid; losing it only logs users out |
| Redis | **Not backed up** | Cache, throttle counters and Celery broker only. In-flight tasks (emails, digests) are lost on loss; beat reschedules |
| File storage | **None exists** | The app stores no uploaded files: voice audio is processed in memory and never persisted (verified: no `FileField`/media storage; only metering rows are kept). If file storage is added, extend this runbook |

## Restore procedure
1. Create an empty database (with the `vector` extension available; the dump contains `CREATE EXTENSION`).
2. `pg_restore --no-owner --exit-on-error -d <new_db> <file>.dump`
3. Provide the **same** `FIELD_ENCRYPTION_KEY`; run `python manage.py migrate --check` (must report nothing pending).
4. Point `DATABASE_URL` at it, start API/worker/beat, smoke test: login, `GET /api/auth/me/`, a BYOK `credentials/<p>/test/`.
5. Rotate nothing unless the dump itself leaked.

## Drill performed (2026-12-06, this environment)
Script: `tools/ops/backup_restore_drill.sh` (non-destructive: restores into a *new* database). Raw output: `docs/ops/drill-output-2026-12-06.txt`.

| Check | Result |
|---|---|
| Source | `shafik_load` after the load test: 38 tables, 15,693 rows |
| Dump (`pg_dump -Fc`) | 948 KB, 0.18 s |
| Restore into a fresh DB | 0.34 s, no errors (`--exit-on-error`) |
| Row counts, every table | **identical** (diff of per-table `count(*)`) |
| pgvector | extension 0.6.0 present after restore |
| Migrations | `migrate --check`: none pending |
| BYOK secret | decrypts correctly with the original key; **fails with `InvalidToken` with a different key** |
| App-level | a load-test user logged in with the restored password hash; `GET /api/auth/me/` → 200 with their workspace |

## Not covered by this drill (be honest)
- Dataset is tiny (≈1 MB). RTO/RPO at realistic size, WAL/PITR, cross-region copy, and backup encryption/retention were **not** tested.
- Restore was same-host, same PostgreSQL major (16). A cross-version restore was not tried.
- A *scheduled, automated, monitored* backup job does not exist yet — only the manual script. **Gate G8 is PASS for the restore mechanics only.**
