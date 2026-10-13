#!/bin/sh
# Daily backup: a compressed dump of the database and an archive of the
# uploaded files, kept for KEEP_DAYS days. Run from cron on the host:
#
#   15 2 * * *  cd /srv/lawintel/deploy && ./backup.sh >> backup.log 2>&1
#
# Copy the backup directory off the machine as well (object storage, another
# host): a backup on the same disk as the database protects against mistakes,
# not against losing the disk.
#
# Restoring is restore.sh. COMPOSE can be set to "podman compose".
set -eu

COMPOSE="${COMPOSE:-docker compose}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP_DIR"

# Written under a temporary name first, so an interrupted run never leaves
# something that looks like a finished backup.
$COMPOSE exec -T postgres pg_dump -U lawintel -Fc lawintel > "$BACKUP_DIR/db-$STAMP.dump.part"
mv "$BACKUP_DIR/db-$STAMP.dump.part" "$BACKUP_DIR/db-$STAMP.dump"

$COMPOSE exec -T web tar -czf - -C /app media > "$BACKUP_DIR/media-$STAMP.tar.gz.part"
mv "$BACKUP_DIR/media-$STAMP.tar.gz.part" "$BACKUP_DIR/media-$STAMP.tar.gz"

find "$BACKUP_DIR" -name 'db-*.dump' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name 'media-*.tar.gz' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name '*.part' -mtime +1 -delete

echo "$(date -Iseconds) backup $STAMP: $(du -h "$BACKUP_DIR/db-$STAMP.dump" | cut -f1) database, $(du -h "$BACKUP_DIR/media-$STAMP.tar.gz" | cut -f1) files"
