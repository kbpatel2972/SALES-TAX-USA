#!/usr/bin/env sh
# Restores a backup into an EMPTY database. Usage: DATABASE_URL=postgresql://... scripts/restore.sh file.dump
set -eu
url="$(printf %s "$DATABASE_URL" | sed 's/+psycopg//')"
if [ "$(psql -At "$url" -c "select count(*) from information_schema.tables where table_schema='public'")" != "0" ]; then
  echo "This database already has tables. Restore into a new, empty database so nothing is overwritten." >&2
  exit 1
fi
pg_restore --no-owner --exit-on-error --single-transaction --dbname="$url" "$1"
echo "Restored"
