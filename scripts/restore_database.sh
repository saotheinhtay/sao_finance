#!/usr/bin/env bash
set -euo pipefail

if [[ "${CONFIRM_RESTORE:-}" != "YES" ]]; then
  echo "Refusing destructive restore. Set CONFIRM_RESTORE=YES to continue." >&2
  exit 2
fi
if [[ -z "${BACKUP_FILE:-}" || ! -f "$BACKUP_FILE" ]]; then
  echo "Set BACKUP_FILE to an existing custom-format pg_dump file." >&2
  exit 2
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "WARNING: this replaces objects in the target sao_finance database."
docker compose exec -T db pg_restore -U sao -d sao_finance --clean --if-exists --no-owner < "$BACKUP_FILE"
echo "Restore command completed. Verify migrations, row counts, and ledger balances before reopening traffic."
