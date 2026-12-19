#!/usr/bin/env bash
# Dump the PLAAI database (pg_dump custom format) and rotate old copies.
# Keeps 7 daily and 4 weekly (Sunday) dumps. Run as root on the server, see docs/DEPLOYMENT.md.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/plaai}"
KEEP_DAILY="${KEEP_DAILY:-7}"
KEEP_WEEKLY="${KEEP_WEEKLY:-4}"

cd "$(dirname "$(readlink -f "$0")")/.."
umask 077
mkdir -p "$BACKUP_DIR/daily" "$BACKUP_DIR/weekly"

name="plaai-$(date +%Y%m%d-%H%M%S).dump"
tmp="$BACKUP_DIR/.$name.partial"
trap 'rm -f "$tmp"' EXIT

# The variables in single quotes are expanded inside the container.
# shellcheck disable=SC2016
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$tmp"
# An unreadable archive must not replace a good copy.
docker compose exec -T postgres pg_restore --list < "$tmp" > /dev/null

mv "$tmp" "$BACKUP_DIR/daily/$name"
if [ "$(date +%u)" = 7 ]; then
  cp "$BACKUP_DIR/daily/$name" "$BACKUP_DIR/weekly/$name"
fi

# File names contain the timestamp, so reverse name order is newest first.
rotate() {
  find "$1" -maxdepth 1 -name 'plaai-*.dump' | sort -r | tail -n "+$(($2 + 1))" | xargs -r rm -f --
}
rotate "$BACKUP_DIR/daily" "$KEEP_DAILY"
rotate "$BACKUP_DIR/weekly" "$KEEP_WEEKLY"

echo "$(date --iso-8601=seconds) OK $BACKUP_DIR/daily/$name ($(stat -c %s "$BACKUP_DIR/daily/$name") B)"
