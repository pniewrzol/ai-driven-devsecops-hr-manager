#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
# Preserve previous tests written for the intentionally vulnerable version.
mkdir -p docs/security/legacy_phase1_tests
for file in tests/test_api.py tests/test_security_r1.py; do
 if [[ -f "$file" ]]; then
   base="$(basename "$file")"
   target="docs/security/legacy_phase1_tests/${base}.txt"
   if [[ -e "$target" ]]; then
     target="docs/security/legacy_phase1_tests/${base}.backup.$(date +%Y%m%d-%H%M%S).txt"
   fi
   mv -- "$file" "$target"
   echo "Zarchiwizowano test niezgodny z nowym RBAC: $file"
 fi
done
# No database or uploaded document is touched by this script.
echo "Gotowe. Teraz: python -m pytest -q"
