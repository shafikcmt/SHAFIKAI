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
: "${AGE_IDENTITY:?}" "${FIELD_ENCRYPTION_KEY:?}"
API_DIR=${API_DIR:-$(cd "$(dirname "$0")/../../apps/api" && pwd)}
PSQL=(psql -X -q -t -A -v ON_ERROR_STOP=1)
fail() { echo "RESTORE VERIFY: FAIL - $*" >&2; exit 1; }

exp=$(jq -r .sha256 "$MAN"); got=$(sha256sum "$ENC" | cut -d' ' -f1)
[ "$exp" = "$got" ] || fail "checksum mismatch (backup corrupted or tampered)"
echo "checksum ok"

"${PSQL[@]}" -d postgres -c "DROP DATABASE IF EXISTS \"$TARGET\" WITH (FORCE)" -c "CREATE DATABASE \"$TARGET\""
t0=$(date +%s)
age -d -i "$AGE_IDENTITY" "$ENC" | pg_restore --no-owner --exit-on-error -d "$TARGET" || fail "decrypt/restore failed"
echo "restored in $(( $(date +%s) - t0 ))s"

mapfile -t want < <(jq -r '.row_counts | to_entries[] | "\(.key)\t\(.value)"' "$MAN" | sort)
mapfile -t have < <("${PSQL[@]}" -d "$TARGET" -F $'\t' -c "
  select relname, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', 'public', relname), false, true, '')))[1]::text
  from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relkind='r' order by relname" | sort)
[ "${want[*]}" = "${have[*]}" ] || fail "row counts differ from the manifest"
echo "row counts match the manifest (${#want[@]} tables)"

base=${DATABASE_URL%/*}
export DATABASE_URL="$base/$TARGET"
( cd "$API_DIR" && python manage.py migrate --check >/dev/null ) || fail "migrations pending on restored DB"
echo "migrations: none pending"
( cd "$API_DIR" && python manage.py verify_byok ) || fail "BYOK credentials not decryptable with the supplied FIELD_ENCRYPTION_KEY"
echo "RESTORE VERIFY: PASS"
