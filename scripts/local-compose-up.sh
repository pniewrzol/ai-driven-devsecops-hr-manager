#!/bin/sh
set -eu

if [ ! -f .env ]; then
    cp .env.example .env
    printf 'Created .env from .env.example; review the local-only settings before continuing.\n'
fi

sh ./scripts/create-local-secrets.sh
docker compose up -d caddy
docker compose exec -T caddy caddy trust --config /etc/caddy/Caddyfile --adapter caddyfile
mkdir -p deploy/local-ca
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt deploy/local-ca/root.crt
chmod 644 deploy/local-ca/root.crt
docker compose build app
docker compose up -d db identity-db keycloak
sh ./scripts/configure-keycloak-client.sh
docker compose up -d app caddy

printf 'Services started. Trust deploy/local-ca/root.crt in your local browser/OS to use https://%s.\n' "$(sed -n 's/^HR_DOMAIN=//p' .env | tail -n 1)"
