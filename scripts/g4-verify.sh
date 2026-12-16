#!/usr/bin/env bash
# Read-only post-deployment checks against approved manifest and effective Compose.
set -euo pipefail
[[ $# == 4 ]] || { echo 'usage: g4-verify.sh DEPLOYMENT MANIFEST SHA OVERRIDE' >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
manifest=$(realpath "$2")
revision=$3
override=$(realpath "$4")
cd "$1"
while IFS= read -r name; do
  case "$name" in HR_*|COMPOSE_*|DOCKER_HOST|DOCKER_CONTEXT) echo "Unset $name" >&2; exit 2;; esac
done < <(compgen -e)
[[ "$(docker context show)" == default ]]
python3 "$here/g4_release.py" "$manifest" "$revision" --check-local
[[ "$(git rev-parse HEAD)" == "$revision" ]]
compose() { docker compose --env-file .env -p hr-manager-remote-demo -f compose.remote-demo.yaml -f "$override" "$@"; }
compose config --quiet
for svc in app db identity-db keycloak caddy; do
  id=$(compose ps -q "$svc")
  [[ -n "$id" && "$id" != *$'\n'* ]]
  expected=$(python3 - "$manifest" "$svc" <<'PY'
import json,sys
key = "postgres" if sys.argv[2] in ("db","identity-db") else sys.argv[2]
print(json.load(open(sys.argv[1]))["images"][key]["image_id"])
PY
)
  [[ "$(docker inspect --format '{{.Image}}' "$id")" == "$expected" ]]
  [[ "$(docker inspect --format '{{.State.Running}}' "$id")" == true ]]
  if [[ "$svc" != caddy ]]; then
    [[ "$(docker inspect --format '{{.State.Health.Status}}' "$id")" == healthy ]]
  fi
done
[[ "$(compose exec -T app id -u)" == 10001 ]]
[[ "$(compose exec -T db psql -X -U hr_owner -d hr -v ON_ERROR_STOP=1 -tAc 'SELECT version_num FROM alembic_version;')" == 20261213_08 ]]
compose exec -T app python -m app.readiness
compose exec -T app python -m app.attachment_audit
echo 'Local verification passed; public network, login and restore acceptance remain separate.'
