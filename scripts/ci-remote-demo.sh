#!/usr/bin/env bash
# Run only on an isolated GitHub Actions runner, using the existing CI registry.
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${HR_IMAGE_REPOSITORY:-}" == localhost:5000/hr-demo ]]
root=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
work="$scratch/hr-manager-remote-demo"
mkdir "$work"
git -C "$root" archive HEAD | tar -x -C "$work"
cd "$work"
cleanup() {
  docker rm -f hr-remote-ci-proxy >/dev/null 2>&1 || true
  if [[ -f .env ]]; then
    docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml down -v --remove-orphans || true
  fi
  sudo ip addr del 10.77.30.10/32 dev lo || true
  rm -rf "$scratch"
}
sudo ip addr add 10.77.30.10/32 dev lo
trap cleanup EXIT
bash scripts/deploy-remote-demo.sh
bash scripts/deploy-remote-demo.sh
compose() { docker compose -p hr-manager-remote-demo -f compose.remote-demo.yaml "$@"; }
[[ $(compose exec -T db psql -X -U hr_owner -d hr -tAc 'SELECT count(*) FROM accounts;') == 19 ]]
[[ $(compose exec -T db psql -X -U hr_owner -d hr -tAc 'SELECT count(*) FROM leave_requests;') == 96 ]]
docker run -d --name hr-remote-ci-proxy --network host \
  -v "$PWD/deploy/Caddyfile.chr.example:/etc/caddy/Caddyfile:ro" \
  -v "$PWD/deploy/local-ca/root.crt:/etc/caddy/hr-origin-ca.crt:ro" \
  hr-caddy:local
proxy() { curl --noproxy '*' -sS -H 'Host: hr-manager.pn-it-services.eu' "$@"; }
for attempt in {1..30}; do
  if proxy --fail http://127.0.0.1:8080/health >/dev/null 2>&1; then break; fi
  sleep 1
done
proxy --fail http://127.0.0.1:8080/identity/realms/hr/.well-known/openid-configuration | python3 -c 'import json,sys; assert json.load(sys.stdin)["issuer"]=="https://hr-manager.pn-it-services.eu/identity/realms/hr"'
[[ $(proxy -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/identity/admin/) == 403 ]]
[[ $(proxy -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/identity/realms/master/.well-known/openid-configuration) == 403 ]]
proxy --fail http://127.0.0.1:8080/portal >/dev/null
echo 'Remote demo: verified TLS origin, public issuer, admin isolation and idempotent data.'
