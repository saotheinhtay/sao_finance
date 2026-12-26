#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ -n "${BACKUP_FILE:-}" && -f "$BACKUP_FILE" ]] || { echo "Set BACKUP_FILE to an existing .dump or .dump.gpg backup." >&2; exit 2; }
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT_DIR"
DB_SERVICE="${DB_SERVICE:-db}"; DB_ADMIN_USER="${POSTGRES_USER:-sao}"; CHECKSUM_FILE="$BACKUP_FILE.sha256"
[[ -f "$CHECKSUM_FILE" ]] || { echo "Missing checksum sidecar: $CHECKSUM_FILE" >&2; exit 1; }
(cd "$(dirname "$BACKUP_FILE")" && sha256sum --check "$(basename "$CHECKSUM_FILE")")
TMP_DIR="$(mktemp -d)"; TEMP_DB="sao_restore_verify_$(date -u +%Y%m%d%H%M%S)_$$"; TEMP_DB="${TEMP_DB//[^a-zA-Z0-9_]/_}"
cleanup(){ docker compose exec -T "$DB_SERVICE" dropdb -U "$DB_ADMIN_USER" --if-exists "$TEMP_DB" >/dev/null 2>&1 || true; rm -rf "$TMP_DIR"; }; trap cleanup EXIT
RESTORE_FILE="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.gpg ]]; then
  [[ -n "${BACKUP_ENCRYPTION_PASSPHRASE_FILE:-}" && -r "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" ]] && command -v gpg >/dev/null 2>&1 || { echo "Encrypted backup requires gpg and passphrase file." >&2; exit 2; }
  RESTORE_FILE="$TMP_DIR/backup.dump"; gpg --batch --quiet --decrypt --passphrase-file "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" --output "$RESTORE_FILE" "$BACKUP_FILE"
fi
docker compose exec -T "$DB_SERVICE" createdb -U "$DB_ADMIN_USER" "$TEMP_DB"
docker compose exec -T "$DB_SERVICE" pg_restore -U "$DB_ADMIN_USER" -d "$TEMP_DB" --exit-on-error --no-owner < "$RESTORE_FILE"
docker compose exec -T "$DB_SERVICE" psql -v ON_ERROR_STOP=1 -U "$DB_ADMIN_USER" -d "$TEMP_DB" -Atc "SELECT version_num FROM alembic_version" > "$TMP_DIR/alembic_version"
[[ -s "$TMP_DIR/alembic_version" ]] || { echo "Restore verification failed: Alembic version missing." >&2; exit 1; }
for table in organizations users memberships ledger_accounts journal_entries journal_lines settlement_batches; do
  EXISTS="$(docker compose exec -T "$DB_SERVICE" psql -U "$DB_ADMIN_USER" -d "$TEMP_DB" -Atc "SELECT to_regclass('public.$table') IS NOT NULL" | tr -d '\r')"
  [[ "$EXISTS" == "t" ]] || { echo "Restore verification failed: required table $table missing." >&2; exit 1; }
done
VERSION="$(tr -d '\r\n' < "$TMP_DIR/alembic_version")"
echo "Restore verification passed in isolated database $TEMP_DB; Alembic revision: $VERSION"
echo "Temporary database will be dropped automatically."
