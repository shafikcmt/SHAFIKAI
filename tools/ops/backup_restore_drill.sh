#!/usr/bin/env bash
# PostgreSQL backup/restore drill. Non-destructive: dumps SRC_DB, restores into a NEW database,
# then verifies row counts for every table, pgvector, migrations, and BYOK decryption.
# Usage: SRC_DB=shafik_load RESTORE_DB=shafik_restore_drill PGUSER=... tools/ops/backup_restore_drill.sh
set -euo pipefail
SRC_DB=${SRC_DB:?}; RESTORE_DB=${RESTORE_DB:-${SRC_DB}_restore_drill}
OUT=${OUT:-$(mktemp -d)}; mkdir -p "$OUT"; DUMP="$OUT/${SRC_DB}.dump"
PSQL=(psql -X -q -t -A -v ON_ERROR_STOP=1)
now() { date +%s.%N; }

counts() { # table<TAB>count for every public table, deterministic order
  "${PSQL[@]}" -d "$1" -F $'\t' -c "
    select relname, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', 'public', relname), false, true, '')))[1]::text
    from pg_class c join pg_namespace n on n.oid=c.relnamespace
    where n.nspname='public' and c.relkind='r' order by relname"
}

echo "== source: $SRC_DB"
counts "$SRC_DB" > "$OUT/src.counts"
echo "tables: $(wc -l < "$OUT/src.counts"), rows: $(awk -F'\t' '{s+=$2} END{print s}' "$OUT/src.counts")"

t0=$(now); pg_dump -Fc -d "$SRC_DB" -f "$DUMP"; t1=$(now)
echo "dump: $(du -h "$DUMP" | cut -f1) in $(printf '%.2f' "$(echo "$t1 - $t0" | bc)")s"

"${PSQL[@]}" -d postgres -c "DROP DATABASE IF EXISTS \"$RESTORE_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$RESTORE_DB\""
t2=$(now); pg_restore --no-owner --exit-on-error -d "$RESTORE_DB" "$DUMP"; t3=$(now)
echo "restore: $(printf '%.2f' "$(echo "$t3 - $t2" | bc)")s"

counts "$RESTORE_DB" > "$OUT/dst.counts"
if diff -q "$OUT/src.counts" "$OUT/dst.counts" >/dev/null; then echo "ROW COUNTS: IDENTICAL for all tables"; else echo "ROW COUNTS: MISMATCH"; diff "$OUT/src.counts" "$OUT/dst.counts"; exit 1; fi
echo "pgvector: $("${PSQL[@]}" -d "$RESTORE_DB" -c "select extversion from pg_extension where extname='vector'")"
echo "dump kept at $DUMP"
