#!/bin/sh
set -eu

deployment_dir="$(dirname "$0")/../deploy/keycloak"
docker compose exec -T keycloak /bin/sh -eu < "$deployment_dir/configure-api-client.sh"
python3 "$deployment_dir/configure-mfa.py" "$@" docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh
