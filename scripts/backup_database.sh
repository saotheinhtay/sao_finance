#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT_DIR"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"; DB_SERVICE="${DB_SERVICE:-db}"
DB_NAME="${POSTGRES_DB:-sao_finance}"; DB_ADMIN_USER="${POSTGRES_USER:-sao}"
mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"; BASE="sao_finance_$STAMP"
TMP_DUMP="$(mktemp "$BACKUP_DIR/.$BASE.XXXXXX")"; FINAL_FILE="$BACKUP_DIR/$BASE.dump"
trap 'rm -f "$TMP_DUMP"' EXIT
docker compose exec -T "$DB_SERVICE" pg_dump -U "$DB_ADMIN_USER" -d "$DB_NAME" -Fc > "$TMP_DUMP"
test -s "$TMP_DUMP"
if [[ -n "${BACKUP_ENCRYPTION_PASSPHRASE_FILE:-}" ]]; then
  [[ -r "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" ]] && command -v gpg >/dev/null 2>&1 || { echo "Encryption requested but gpg/passphrase file unavailable." >&2; exit 1; }
  FINAL_FILE="$FINAL_FILE.gpg"
  gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$BACKUP_ENCRYPTION_PASSPHRASE_FILE" --output "$BACKUP_DIR/.$BASE.dump.gpg.tmp" "$TMP_DUMP"
  mv "$BACKUP_DIR/.$BASE.dump.gpg.tmp" "$FINAL_FILE"
else mv "$TMP_DUMP" "$FINAL_FILE"; fi
chmod 600 "$FINAL_FILE"
(cd "$BACKUP_DIR" && sha256sum "$(basename "$FINAL_FILE")" > "$(basename "$FINAL_FILE").sha256.tmp" && mv "$(basename "$FINAL_FILE").sha256.tmp" "$(basename "$FINAL_FILE").sha256")
SERVER_VERSION="$(docker compose exec -T "$DB_SERVICE" psql -U "$DB_ADMIN_USER" -d "$DB_NAME" -Atc 'SHOW server_version' | tr -d '\r')"
DB_SIZE="$(docker compose exec -T "$DB_SERVICE" psql -U "$DB_ADMIN_USER" -d "$DB_NAME" -Atc 'SELECT pg_database_size(current_database())' | tr -d '\r')"
CHECKSUM="$(sha256sum "$FINAL_FILE" | awk '{print $1}')"; SIZE_BYTES="$(wc -c < "$FINAL_FILE" | tr -d ' ')"
python3 - "$FINAL_FILE.manifest.json.tmp" "$FINAL_FILE" "$STAMP" "$DB_NAME" "$SERVER_VERSION" "$DB_SIZE" "$SIZE_BYTES" "$CHECKSUM" <<'PY'
import json, pathlib, sys
out, file_name, timestamp, db_name, version, db_size, size, checksum = sys.argv[1:]
pathlib.Path(out).write_text(json.dumps({"format_version":1,"created_at_utc":timestamp,"database":db_name,"postgres_server_version":version,"database_size_bytes":int(db_size),"backup_file":pathlib.Path(file_name).name,"backup_size_bytes":int(size),"sha256":checksum}, indent=2)+"\n", encoding="utf-8")
PY
mv "$FINAL_FILE.manifest.json.tmp" "$FINAL_FILE.manifest.json"
chmod 600 "$FINAL_FILE.sha256" "$FINAL_FILE.manifest.json"
echo "Backup created: $FINAL_FILE"; echo "Manifest: $FINAL_FILE.manifest.json"
