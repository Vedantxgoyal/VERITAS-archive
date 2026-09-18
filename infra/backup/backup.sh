#!/bin/sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
INTERVAL_HOURS="${BACKUP_INTERVAL_HOURS:-24}"
PGHOST="${PGHOST:-postgres}"
PGUSER="${PGUSER:-veritas}"
PGDATABASE="${PGDATABASE:-veritas}"
export PGHOST PGUSER PGDATABASE

log() {
  printf '%s backup: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1"
}

run_backup() {
  timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
  target="${BACKUP_DIR}/${PGDATABASE}-${timestamp}.dump"
  partial="${target}.partial"

  if pg_dump --format=custom --no-owner --file="$partial"; then
    mv "$partial" "$target"
    chmod 600 "$target"
    log "created $target ($(wc -c < "$target") bytes)"
  else
    rm -f "$partial"
    log "FAILED to create backup"
    return 1
  fi

  find "$BACKUP_DIR" -name "${PGDATABASE}-*.dump" -type f -mtime +"$RETENTION_DAYS" -print -delete |
    while read -r removed; do log "pruned $removed"; done
}

mkdir -p "$BACKUP_DIR"

if [ "${1:-loop}" = "once" ]; then
  run_backup
  exit $?
fi

while true; do
  run_backup || true
  sleep "$((INTERVAL_HOURS * 3600))"
done
