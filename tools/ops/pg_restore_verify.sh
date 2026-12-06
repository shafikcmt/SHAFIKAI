#!/usr/bin/env bash
# Restore an encrypted backup into a NEW database and verify it (checksum, row counts vs the manifest,
# migrations, BYOK decryptability). Never touches the source database.
#
#   FIELD_ENCRYPTION_KEY=<the SEPARATELY STORED key> AGE_IDENTITY=/path/to/age-key.txt \
#   tools/ops/pg_restore_verify.sh <backup.dump.age> <manifest.json> <new_db_name>
#
# Needs: age, pg_restore, psql, jq, a Python env that can run apps/api/manage.py (DATABASE_URL is set for the target here).
set -euo pipefail
ENC=${1:?backup file}; MAN=${2:?manifest}; TARGET=${3:?new database name}
: "${AGE_IDENTITY:?}" "${FIELD_ENCRYPTION_KEY:?}" "${DATABASE_URL:?}"
API_DIR=${API_DIR:-$(cd "$(dirname "$0")/../../apps/api" && pwd)}
PSQL=(psql -X -q -t -A -v ON_ERROR_STOP=1)
# Split DATABASE_URL into server part, source db name and optional ?query (e.g. ?sslmode=require), never echoed.
URL_NOQ=${DATABASE_URL%%\?*}; QS=""; case "$DATABASE_URL" in *\?*) QS="?${DATABASE_URL#*\?}";; esac
BASE=${URL_NOQ%/*}; SRC_DB=${URL_NOQ##*/}
conn() { printf '%s/%s%s' "$BASE" "$1" "$QS"; }   # connection string for database $1 on the same server, keeping the query
# SAFETY: this script DROPs the target database first. Never let it point at the database DATABASE_URL names.
[ "$TARGET" != "$SRC_DB" ] || { echo "RESTORE VERIFY: refusing - target '$TARGET' is the database named in DATABASE_URL" >&2; exit 2; }
case "$TARGET" in *[!A-Za-z0-9_]*|"") echo "RESTORE VERIFY: refusing - target name must be [A-Za-z0-9_]+" >&2; exit 2;; esac
fail() { echo "RESTORE VERIFY: FAIL - $*" >&2; exit 1; }

exp=$(jq -r .sha256 "$MAN"); got=$(sha256sum "$ENC" | cut -d' ' -f1)
[ "$exp" = "$got" ] || fail "checksum mismatch (backup corrupted or tampered)"
echo "checksum ok"

"${PSQL[@]}" -d "$(conn postgres)" -c "DROP DATABASE IF EXISTS \"$TARGET\" WITH (FORCE)" -c "CREATE DATABASE \"$TARGET\""
t0=$(date +%s)
age -d -i "$AGE_IDENTITY" "$ENC" | pg_restore --no-owner --exit-on-error -d "$(conn "$TARGET")" || fail "decrypt/restore failed"
echo "restored in $(( $(date +%s) - t0 ))s"

mapfile -t want < <(jq -r '.row_counts | to_entries[] | "\(.key)\t\(.value)"' "$MAN" | sort)
mapfile -t have < <("${PSQL[@]}" -d "$(conn "$TARGET")" -F $'\t' -c "
  select relname, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', 'public', relname), false, true, '')))[1]::text
  from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relkind='r' order by relname" | sort)
[ "${want[*]}" = "${have[*]}" ] || fail "row counts differ from the manifest"
echo "row counts match the manifest (${#want[@]} tables)"

export DATABASE_URL="$(conn "$TARGET")"
( cd "$API_DIR" && python manage.py migrate --check >/dev/null ) || fail "migrations pending on restored DB"
echo "migrations: none pending"
( cd "$API_DIR" && python manage.py verify_byok --min "${BYOK_MIN:-1}" ) || fail "BYOK credentials not decryptable with the supplied FIELD_ENCRYPTION_KEY"
echo "RESTORE VERIFY: PASS"
