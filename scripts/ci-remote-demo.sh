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
# Regression: release the static endpoint, then allocate dynamic endpoints first.
# Disposable CI project only; volumes and CA must survive.
sha256sum deploy/local-ca/root.crt > "$scratch/ca.sha256"
compose down
compose up -d --wait db identity-db keycloak app
compose up -d caddy
docker network inspect hr-manager-remote-demo_frontend | python3 -c '
import ipaddress, json, sys
n=json.load(sys.stdin)[0]
p=n["IPAM"]["Config"][0]
assert p["Subnet"]=="172.30.1.0/24" and p["IPRange"]=="172.30.1.128/25"
ips={v["Name"]:ipaddress.ip_interface(v["IPv4Address"]).ip for v in n["Containers"].values()}
assert ips["hr-manager-remote-demo-caddy-1"]==ipaddress.ip_address("172.30.1.2")
for service in ("app","keycloak"):
    assert ips["hr-manager-remote-demo-"+service+"-1"] in ipaddress.ip_network(p["IPRange"])
'
compose cp caddy:/data/caddy/pki/authorities/local/root.crt "$scratch/restarted-root.crt"
cmp deploy/local-ca/root.crt "$scratch/restarted-root.crt"
sha256sum -c "$scratch/ca.sha256"
[[ $(compose exec -T db psql -X -U hr_owner -d hr -tAc 'SELECT count(*) FROM accounts;') == 19 ]]
[[ $(compose exec -T db psql -X -U hr_owner -d hr -tAc 'SELECT count(*) FROM leave_requests;') == 96 ]]
compose exec -T app python -m app.attachment_audit
compose exec -T app python - <<'PYTHON'
import os
from pathlib import Path

allowed = {"db_app_password", "keycloak_api_client_secret", "keycloak_iam_client_secret"}
mounted = list(Path("/run/secrets").iterdir())
assert os.getuid() == 10001
assert {p.name for p in mounted} == allowed
assert all(os.access(p, os.R_OK) and not os.access(p, os.W_OK) for p in mounted)
PYTHON
for service in app caddy db identity-db keycloak; do
  compose exec -T "$service" sh -ec 'grep -Eq "^NoNewPrivs:[[:space:]]+1$" /proc/1/status'
done
compose exec -T keycloak sh -ec '
  test "$(id -u)" = 1000
  grep -Eq "^Uid:[[:space:]]+1000[[:space:]]+1000" /proc/1/status
  grep -Eq "^CapEff:[[:space:]]+0+$" /proc/1/status
  for secret in keycloak_db_password keycloak_bootstrap_admin_password keycloak_api_client_secret keycloak_iam_client_secret; do
    # Read through the kernel (ACL-aware) without printing the secret.
    cat "/run/secrets/$secret" >/dev/null
    # Check the actual bind mount rather than BusyBox mode-bit tests.
    grep -Eq " /run/secrets/$secret ([^ ]*,)?ro(,| )" /proc/self/mountinfo
  done
'
echo 'IPAM regression: dynamic services started before static Caddy.'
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
