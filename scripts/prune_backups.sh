#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/backups}"; KEEP_COUNT="${KEEP_COUNT:-14}"; APPLY=false
if [[ "${1:-}" == "--apply" ]]; then APPLY=true; elif [[ $# -gt 0 ]]; then echo "Usage: $0 [--apply] (default dry-run)" >&2; exit 2; fi
[[ "$KEEP_COUNT" =~ ^[1-9][0-9]*$ ]] || { echo "KEEP_COUNT must be a positive integer." >&2; exit 2; }
[[ -d "$BACKUP_DIR" ]] || { echo "No backup directory: $BACKUP_DIR"; exit 0; }
mapfile -t backups < <(find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'sao_finance_*.dump' -o -name 'sao_finance_*.dump.gpg' \) -printf '%f\n' | sort -r)
if (( ${#backups[@]} <= KEEP_COUNT )); then echo "Nothing to prune: ${#backups[@]} backup(s), keep $KEEP_COUNT."; exit 0; fi
for ((i=KEEP_COUNT; i<${#backups[@]}; i++)); do
  file="${backups[$i]}"; for suffix in "" ".sha256" ".manifest.json"; do
    target="$BACKUP_DIR/$file$suffix"; if [[ -f "$target" ]]; then
      if [[ "$APPLY" == true ]]; then rm -- "$target"; echo "Deleted $target"; else echo "Would delete $target"; fi
    fi
  done
done
[[ "$APPLY" == true ]] || echo "Dry run only. Re-run with --apply to delete older backup sets."
