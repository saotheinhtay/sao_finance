#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/backups}"
KEEP_COUNT="${KEEP_COUNT:-14}"
APPLY=false
if [[ "${1:-}" == "--apply" ]]; then APPLY=true; elif [[ $# -gt 0 ]]; then echo "Usage: $0 [--apply] (default dry-run)" >&2; exit 2; fi
[[ "$KEEP_COUNT" =~ ^[1-9][0-9]*$ ]] || { echo "KEEP_COUNT must be a positive integer." >&2; exit 2; }
[[ -d "$BACKUP_DIR" ]] || { echo "No backup directory: $BACKUP_DIR"; exit 0; }
mapfile -t candidates < <(find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'sao_finance_*.dump' -o -name 'sao_finance_*.dump.gpg' \) -printf '%f\n' | sort -r)
verified=()
for file in "${candidates[@]}"; do
  sidecar="$BACKUP_DIR/$file.sha256"
  if [[ -f "$sidecar" ]] && (cd "$BACKUP_DIR" && sha256sum --check --status "$(basename "$sidecar")"); then
    verified+=("$file")
  else
    echo "Preserving unverified backup for manual review: $file"
  fi
done
if (( ${#verified[@]} <= KEEP_COUNT )); then echo "Nothing to prune: ${#verified[@]} verified backup(s), keep $KEEP_COUNT."; exit 0; fi
for ((i=KEEP_COUNT; i<${#verified[@]}; i++)); do
  file="${verified[$i]}"
  for suffix in "" ".sha256" ".manifest.json"; do
    target="$BACKUP_DIR/$file$suffix"
    if [[ -f "$target" ]]; then
      if [[ "$APPLY" == true ]]; then rm -- "$target"; echo "Deleted $target"; else echo "Would delete $target"; fi
    fi
  done
done
[[ "$APPLY" == true ]] || echo "Dry run only. Re-run with --apply to delete older verified backup sets."
