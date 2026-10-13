#!/bin/sh
# Restores a database dump made by backup.sh.
#
#   ./restore.sh backups/db-20261013-021500.dump            # into a scratch database, to check it
#   ./restore.sh backups/db-20261013-021500.dump lawintel   # over the live database
#
# With no second argument the dump goes into a new database called
# lawintel_restore, which touches nothing in use: do this first, look at the
# counts it prints, and only then restore over the live one.
#
# Restoring over the live database replaces everything in it. Stop the
# application first:  docker compose stop web worker beat
#
# Uploaded files are restored separately:
#   docker compose exec -T web tar -xzf - -C /app < backups/media-<stamp>.tar.gz
set -eu

COMPOSE="${COMPOSE:-docker compose}"
DUMP="${1:?usage: restore.sh <dump file> [database]}"
TARGET="${2:-lawintel_restore}"

psql() { $COMPOSE exec -T postgres psql -U lawintel -v ON_ERROR_STOP=1 "$@"; }

if [ "$TARGET" = "lawintel" ]; then
    printf 'This replaces the LIVE database with %s. Type "restore" to continue: ' "$DUMP"
    read -r answer
    [ "$answer" = "restore" ] || { echo "Cancelled."; exit 1; }
    $COMPOSE exec -T postgres pg_restore -U lawintel -d lawintel --clean --if-exists --no-owner < "$DUMP"
else
    psql -d postgres -c "DROP DATABASE IF EXISTS \"$TARGET\""
    psql -d postgres -c "CREATE DATABASE \"$TARGET\""
    $COMPOSE exec -T postgres pg_restore -U lawintel -d "$TARGET" --no-owner < "$DUMP"
fi

echo "Restored into $TARGET:"
psql -d "$TARGET" -At -c "
    SELECT 'users: '     || count(*) FROM accounts_user
    UNION ALL SELECT 'documents: ' || count(*) FROM documents_document
    UNION ALL SELECT 'matters: '   || count(*) FROM practice_matter
    UNION ALL SELECT 'chat messages: ' || count(*) FROM rag_chatmessage"
