#!/usr/bin/env bash
# Explicit deployment path; no implicit production mutations.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cmd=${1:-help}
if (( $# )); then shift; fi
case "$cmd" in
  status) exec bash "$here/g4-inventory.sh" "$@" ;;
  preflight) exec python3 "$here/g4_release.py" "$@" ;;
  backup) exec bash "$here/g4-backup.sh" "$@" ;;
  verify-backup) exec python3 "$here/g4_backup_check.py" "$@" ;;
  encrypt) exec bash "$here/g4-encrypt.sh" "$@" ;;
  verify) exec bash "$here/g4-verify.sh" "$@" ;;
  update|restore|rollback)
    echo "Use the operator-controlled procedure in docs/deployment/g4-operations.md. Unattended mutation is not enabled." >&2
    exit 2 ;;
  help) printf '%s\n' 'status DEPLOYMENT' 'preflight MANIFEST SHA [--pull|--check-local] [--override FILE]' 'backup DEPLOYMENT NEW_BACKUP --confirm-offline' 'verify-backup BACKUP' 'encrypt BACKUP AGE_RECIPIENT NEW_FILE' 'verify DEPLOYMENT MANIFEST SHA OVERRIDE' 'update/restore/rollback: controlled procedure only' ;;
  *) echo "Unknown command: $cmd" >&2; exit 2 ;;
esac
