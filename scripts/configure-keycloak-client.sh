#!/bin/sh
set -eu

docker compose exec -T keycloak /bin/sh -eu < "$(dirname "$0")/../deploy/keycloak/configure-api-client.sh"
