#!/bin/sh
set -eu

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
  echo "usage: restore.sh <backup-file> [target-database]" >&2
  exit 64
fi

BACKUP_FILE="$1"
PGHOST="${PGHOST:-postgres}"
PGUSER="${PGUSER:-veritas}"
PGDATABASE="${PGDATABASE:-veritas}"
TARGET_DATABASE="${2:-${PGDATABASE}_restore}"
export PGHOST PGUSER

if [ "$TARGET_DATABASE" = "$PGDATABASE" ]; then
  echo "refusing to restore over the live database '$PGDATABASE'; pick another target" >&2
  exit 65
fi

[ -f "$BACKUP_FILE" ] || { echo "backup file not found: $BACKUP_FILE" >&2; exit 66; }

psql --dbname=postgres --quiet --command "DROP DATABASE IF EXISTS \"$TARGET_DATABASE\""
psql --dbname=postgres --quiet --command "CREATE DATABASE \"$TARGET_DATABASE\""
pg_restore --dbname="$TARGET_DATABASE" --no-owner --exit-on-error "$BACKUP_FILE"

echo "restored $BACKUP_FILE into database '$TARGET_DATABASE'"
