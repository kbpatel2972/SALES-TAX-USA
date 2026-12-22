#!/usr/bin/env sh
# Writes a full backup, uploaded documents included. Usage: DATABASE_URL=postgresql://... scripts/backup.sh [folder]
set -eu
dir="${1:-backups}"
mkdir -p "$dir"
file="$dir/salt-$(date +%Y%m%d-%H%M%S).dump"
umask 077
pg_dump --format=custom --no-owner --file="$file" "$(printf %s "$DATABASE_URL" | sed 's/+psycopg//')"
echo "$file"
