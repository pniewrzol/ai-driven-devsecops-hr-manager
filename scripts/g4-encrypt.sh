#!/usr/bin/env bash
# Export a verified copy using age public-key encryption, without deleting source.
set -Eeuo pipefail
umask 077
[[ $# == 3 ]] || { echo 'usage: g4-encrypt.sh BACKUP AGE_RECIPIENT NEW_FILE' >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "$1")
out=$(realpath -m "$3")
[[ "$2" =~ ^age1[0-9a-z]+$ && "$out" != "$src" && "$out" != "$src/"* && ! -e "$out" ]] || exit 2
command -v age >/dev/null
python3 "$here/g4_backup_check.py" "$src"
tmp=$(mktemp --tmpdir="$(dirname "$out")" .g4-encrypted.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
# Include only the exact expected components, never unrelated files.
tar -C "$src" -cf - revision images.txt images.tar hr.dump hr-globals.sql identity.dump identity-globals.sql schema uploads.tar caddy-data.tar caddy-config.tar config.tar hr.toc identity.toc SHA256SUMS CAPTURE_COMPLETE |
  age -r "$2" -o "$tmp"
test -s "$tmp"
ln -- "$tmp" "$out"
echo 'Encrypted export created; verify decryption on isolated recovery host. Source retained.'
