#!/bin/sh
set -eu

umask 077
mkdir -p deploy/secrets
chmod 700 deploy/secrets

create_secret() {
    secret_file="$1"
    if [ ! -f "$secret_file" ]; then
        openssl rand -hex 32 > "$secret_file"
    fi
    chmod 600 "$secret_file"
}

create_secret deploy/secrets/hr-db-owner-password
create_secret deploy/secrets/hr-db-app-password
create_secret deploy/secrets/keycloak-db-password
create_secret deploy/secrets/keycloak-bootstrap-admin-password
create_secret deploy/secrets/keycloak-api-client-secret
create_secret deploy/secrets/keycloak-iam-client-secret

printf 'Created or verified local secret files with directory mode 700 and file mode 600.\n'
