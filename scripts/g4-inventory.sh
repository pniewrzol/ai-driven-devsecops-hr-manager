#!/usr/bin/env bash
# Read-only inventory. Never print environment values, secret contents or logs.
set -euo pipefail
cd "${1:-$(dirname "$0")/..}"
project=hr-manager-remote-demo
compose() { docker compose --env-file .env -p "$project" -f compose.remote-demo.yaml "$@"; }
[[ -f .env ]] || { echo "Missing .env; use existing remote deployment checkout" >&2; exit 1; }
unset COMPOSE_ENV_FILES COMPOSE_PROFILES
printf '=== Host ===\n'
date -u +%FT%TZ
uname -sr
grep '^PRETTY_NAME=' /etc/os-release
docker version --format '{{.Server.Version}}'
docker compose version
df -hP .
free -m
printf '\n=== Checkout ===\n'
git rev-parse HEAD
git status --porcelain --untracked-files=no | wc -l
printf '\n=== Services ===\n'
compose config --quiet
compose ps -a
for service in app db identity-db keycloak caddy; do
  id=$(compose ps -q "$service")
  if [[ -z "$id" ]]; then printf '%s: NOT RUNNING\n' "$service"; continue; fi
  docker inspect --format '{{.Name}} image={{.Config.Image}} id={{.Image}} restart={{.HostConfig.RestartPolicy.Name}} readonly={{.HostConfig.ReadonlyRootfs}}' "$id"
  docker inspect --format '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} -> {{.Destination}}{{println}}{{end}}{{end}}' "$id"
  docker image inspect "$(docker inspect --format '{{.Image}}' "$id")" --format '{{json .RepoDigests}}'
done
printf '\n=== Networks ===\n'
for network in frontend database identity_database; do
  docker network inspect "${project}_$network" --format '{{.Name}} internal={{.Internal}} IPAM={{json .IPAM.Config}}' || printf '%s: unavailable\n' "$network"
done
printf '\n=== Schema ===\n'
compose exec -T db psql -X -U hr_owner -d hr -v ON_ERROR_STOP=1 -tAc 'SELECT version_num FROM alembic_version;'
printf '\n=== Origin CA ===\n'
openssl x509 -in deploy/local-ca/root.crt -noout -fingerprint -sha256 -dates
printf '\n=== Process and attachment checks ===\n'
compose exec -T app id -u
failed=0
for module in app.readiness app.attachment_audit; do
  if compose exec -T app python -c 'import importlib.util,sys; sys.exit(0 if importlib.util.find_spec(sys.argv[1]) else 3)' "$module"; then
    compose exec -T app python -m "$module" || failed=1
  else
    printf '%s: unavailable or cannot be inspected on current image; NOT VERIFIED\n' "$module"
    failed=1
  fi
done
printf '\n=== Storage ===\n'
docker system df
exit "$failed"
