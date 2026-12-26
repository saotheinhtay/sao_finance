#!/usr/bin/env bash
set -euo pipefail
[[ "${CONFIRM_RESTORE:-}" == "YES" ]] || { echo "Refusing destructive restore. Set CONFIRM_RESTORE=YES." >&2; exit 2; }
[[ -n "${BACKUP_FILE:-}" && -f "$BACKUP_FILE" ]] || { echo "Set BACKUP_FILE to an existing custom-format backup." >&2; exit 2; }
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT_DIR"
DB_SERVICE="${DB_SERVICE:-db}"; DB_NAME="${RESTORE_DATABASE:-${POSTGRES_DB:-sao_finance}}"; DB_ADMIN_USER="${POSTGRES_USER:-sao}"
CHECKSUM_FILE="$BACKUP_FILE.sha256"; [[ -f "$CHECKSUM_FILE" ]] || { echo "Missing checksum sidecar: $CHECKSUM_FILE" >&2; exit 1; }
(cd "$(dirname "$BACKUP_FILE")" && sha256sum --check "$(basename "$CHECKSUM_FILE")")
TMP_DIR="$(mktemp -d)"; trap 'rm -rf "$TMP_DIR"' EXIT; RESTORE_FILE="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.gpg ]]; then
  [[ -n "${BACKUP_ENCRYPTION_PASSPHRASE_FILE:-}" && -r "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" ]] && command -v gpg >/dev/null 2>&1 || { echo "Encrypted backup requires gpg and passphrase file." >&2; exit 2; }
  RESTORE_FILE="$TMP_DIR/backup.dump"; gpg --batch --quiet --decrypt --passphrase-file "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" --output "$RESTORE_FILE" "$BACKUP_FILE"
fi
echo "WARNING: destructive restore into database '$DB_NAME'. Restore to staging first."
docker compose exec -T "$DB_SERVICE" pg_restore -U "$DB_ADMIN_USER" -d "$DB_NAME" --clean --if-exists --exit-on-error --no-owner < "$RESTORE_FILE"
echo "Restore command completed. Run scripts/verify_restore.sh and verify ledger balances before reopening traffic."
