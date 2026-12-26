#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for day in 01 02 03; do
  file="sao_finance_202612${day}T000000Z.dump"
  printf 'fixture-%s' "$day" > "$TMP/$file"
  (cd "$TMP" && sha256sum "$file" > "$file.sha256")
  printf '{"backup_file":"%s"}\n' "$file" > "$TMP/$file.manifest.json"
done
printf 'corrupt' > "$TMP/sao_finance_20261204T000000Z.dump"
BACKUP_DIR="$TMP" KEEP_COUNT=2 bash "$ROOT_DIR/scripts/prune_backups.sh" > "$TMP/dry-run.log"
[[ -f "$TMP/sao_finance_20261201T000000Z.dump" ]]
[[ -f "$TMP/sao_finance_20261204T000000Z.dump" ]]
grep -q 'Would delete .*sao_finance_20261201T000000Z.dump' "$TMP/dry-run.log"
BACKUP_DIR="$TMP" KEEP_COUNT=2 bash "$ROOT_DIR/scripts/prune_backups.sh" --apply > "$TMP/apply.log"
[[ -f "$TMP/sao_finance_20261203T000000Z.dump" ]]
[[ -f "$TMP/sao_finance_20261202T000000Z.dump" ]]
[[ ! -e "$TMP/sao_finance_20261201T000000Z.dump" ]]
[[ ! -e "$TMP/sao_finance_20261201T000000Z.dump.sha256" ]]
[[ -f "$TMP/sao_finance_20261204T000000Z.dump" ]]
echo "Backup retention safety tests passed."
