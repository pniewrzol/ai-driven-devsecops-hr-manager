#!/bin/sh
set -eu

if [ ! -f .env ]; then
    cp .env.example .env
    printf 'Created .env from .env.example; review the local-only settings before continuing.\n'
fi

for cmd in docker python3 openssl setfacl; do
    command -v "$cmd" >/dev/null || { printf 'Missing %s (install the acl package for setfacl).\n' "$cmd" >&2; exit 1; }
done
sh ./scripts/create-local-secrets.sh
# Compose file-backed secrets retain host ownership. Grant only the app UID
# access to the three runtime secrets and the owner secret used for migrations.
docker compose config --format json | python3 ./scripts/local-secret-acl.py
docker compose build app db keycloak caddy
docker compose up -d caddy
docker compose exec -T caddy caddy trust --config /etc/caddy/Caddyfile --adapter caddyfile
mkdir -p deploy/local-ca
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt deploy/local-ca/root.crt
chmod 644 deploy/local-ca/root.crt
docker compose up -d db identity-db keycloak
sh ./scripts/configure-keycloak-client.sh
# Copying the CA can replace the host file behind an existing bind mount.
# Recreate the app so it always mounts the current certificate.
docker compose up -d --force-recreate app
if ! docker compose exec -T app sh -c 'byte=$(head -c 1 /run/certs/local-root.crt) && [ -n "$byte" ]'; then
    printf 'The app cannot read its mounted identity CA certificate. Check HR_LOCAL_CA_CERT_FILE and restart the app.\n' >&2
    exit 1
fi

printf 'Services started. Trust deploy/local-ca/root.crt in your local browser/OS to use https://%s.\n' "$(sed -n 's/^HR_DOMAIN=//p' .env | tail -n 1)"
