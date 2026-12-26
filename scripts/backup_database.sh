#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT="$BACKUP_DIR/sao_finance_$STAMP.dump"

docker compose exec -T db pg_dump -U sao -d sao_finance -Fc > "$OUTPUT"
chmod 600 "$OUTPUT"
echo "Database backup created: $OUTPUT"
