#!/usr/bin/env bash
# Encrypted PostgreSQL backup with off-host upload. Run on the DB/app host from cron or a systemd timer.
# The dump is streamed through `age` so PLAINTEXT NEVER TOUCHES DISK. Only the PUBLIC key lives on
# this host; the private key (identity) is kept elsewhere (password manager / second person).
#
# Required env:
#   DATABASE_URL            postgres://... (or standard PG* vars with DATABASE_URL unset)
#   BACKUP_AGE_RECIPIENT    age public key (age1...)
#   BACKUP_UPLOAD_CMD       command template that copies {file} off-host, e.g.
#                           'aws s3 cp {file} s3://my-bucket/shafik/'   |   'rclone copyto {file} remote:shafik/$(basename {file})'
#                           |   'scp -q {file} backup@host:/srv/backups/'
# Optional env:
#   BACKUP_DIR (default /var/backups/shafik)  BACKUP_KEEP_LOCAL (default 3)
#   BACKUP_HEARTBEAT_URL    GET after success (dead-man's switch, e.g. healthchecks.io): a MISSED backup alerts
#   BACKUP_FAIL_URL         GET on failure
set -euo pipefail
: "${BACKUP_AGE_RECIPIENT:?}" "${BACKUP_UPLOAD_CMD:?}"
DIR=${BACKUP_DIR:-/var/backups/shafik}; KEEP=${BACKUP_KEEP_LOCAL:-3}
DB=${DATABASE_URL:-}
STAMP=$(date -u +%Y%m%dT%H%M%SZ); NAME="shafik-$STAMP"
umask 077; mkdir -p "$DIR"
trap 'rc=$?; [ $rc -ne 0 ] && { echo "BACKUP FAILED rc=$rc" >&2; [ -n "${BACKUP_FAIL_URL:-}" ] && curl -fsS -m 10 "$BACKUP_FAIL_URL" >/dev/null || true; }' EXIT

ENC="$DIR/$NAME.dump.age"; MAN="$DIR/$NAME.manifest.json"
start=$(date +%s)
pg_dump -Fc ${DB:+-d "$DB"} | age -r "$BACKUP_AGE_RECIPIENT" > "$ENC"
[ -s "$ENC" ] || { echo "empty backup" >&2; exit 1; }
SHA=$(sha256sum "$ENC" | cut -d' ' -f1)

COUNTS=$(psql -X -q -t -A ${DB:+-d "$DB"} -F $'\t' -c "
  select relname, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', 'public', relname), false, true, '')))[1]::text
  from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relkind='r' order by relname" |
  awk -F'\t' 'BEGIN{printf "{"} {printf "%s\"%s\":%s", (NR>1?",":""), $1, $2} END{printf "}"}')
printf '{"name":"%s","created_utc":"%s","encrypted_file":"%s","sha256":"%s","bytes":%s,"row_counts":%s}\n' \
  "$NAME" "$STAMP" "$(basename "$ENC")" "$SHA" "$(stat -c %s "$ENC")" "$COUNTS" > "$MAN"

for f in "$ENC" "$MAN"; do eval "${BACKUP_UPLOAD_CMD//\{file\}/$f}"; done
echo "backup ok: $NAME ($(du -h "$ENC" | cut -f1), $(( $(date +%s) - start ))s, sha256 ${SHA:0:12}...)"

# keep only the newest $KEEP local copies (off-host retention is the bucket's lifecycle policy)
ls -1t "$DIR"/shafik-*.dump.age 2>/dev/null | tail -n +$((KEEP+1)) | while read -r old; do rm -f "$old" "${old%.dump.age}.manifest.json"; done
[ -n "${BACKUP_HEARTBEAT_URL:-}" ] && curl -fsS -m 10 "$BACKUP_HEARTBEAT_URL" >/dev/null
trap - EXIT
