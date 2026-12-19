#!/usr/bin/env bash
# Audit the committed test-tool lock and the exact vendored runtime version.
# The temporary install is for verification only; it is never used to build the app.
set -euo pipefail
cd "$(dirname "$0")/.."
reports="$PWD/reports"
mkdir -p "$reports"
failed=0
npm audit --package-lock-only --audit-level=high --json > "$reports/npm-audit.json" || failed=1

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
shopt -s nullglob
vendors=(app/web/keycloak-js-*)
[[ ${#vendors[@]} = 1 && -d "${vendors[0]}" ]]
vendor="${vendors[0]}"
node - "$vendor" "$work" <<'JS'
const fs = require('node:fs');
const path = require('node:path');
const [vendor, work] = process.argv.slice(2);
const pkg = JSON.parse(fs.readFileSync(path.join(vendor, 'package.json'), 'utf8'));
if (pkg.name !== 'keycloak-js' || !/^\d+\.\d+\.\d+$/.test(pkg.version) ||
    path.basename(vendor) !== 'keycloak-js-' + pkg.version) throw Error('Unexpected vendored package metadata');
fs.writeFileSync(path.join(work, 'package.json'), JSON.stringify({
  name: 'hr-vendored-frontend-audit', private: true, dependencies: {'keycloak-js': pkg.version}
}, null, 2));
JS
npm --prefix "$work" install --package-lock-only --ignore-scripts --no-audit --no-fund
cp "$work/package-lock.json" "$reports/keycloak-js-audit-lock.json"
npm --prefix "$work" audit --package-lock-only --audit-level=high --json > "$reports/keycloak-js-npm-audit.json" || failed=1
npm --prefix "$work" ci --ignore-scripts --no-audit --no-fund
# Check every deployed JS module against the exact registry release.
modules=("$vendor"/lib/*.js)
[[ ${#modules[@]} -gt 0 ]]
for file in "${modules[@]}"; do
  cmp "$file" "$work/node_modules/keycloak-js/lib/${file##*/}"
done
exit "$failed"
