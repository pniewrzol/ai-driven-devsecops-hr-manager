#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    printf 'Keycloak bootstrap entrypoint must start as root to read Docker secrets\n' >&2
    exit 1
fi

read_secret() {
    if [ ! -r "$1" ]; then
        printf 'Required secret file is not readable: %s\n' "$1" >&2
        exit 1
    fi
    tr -d '\r\n' < "$1"
}

KC_DB_PASSWORD="$(read_secret /run/secrets/keycloak_db_password)"
if [ -z "$KC_DB_PASSWORD" ]; then
    printf 'Keycloak database password file is empty\n' >&2
    exit 1
fi
export KC_DB_PASSWORD

if [ -r /run/secrets/keycloak_bootstrap_admin_password ]; then
    KC_BOOTSTRAP_ADMIN_PASSWORD="$(read_secret /run/secrets/keycloak_bootstrap_admin_password)"
    if [ -z "$KC_BOOTSTRAP_ADMIN_PASSWORD" ]; then
        printf 'Keycloak bootstrap administrator password file is empty\n' >&2
        exit 1
    fi
    export KC_BOOTSTRAP_ADMIN_PASSWORD
fi

case "${HR_DOMAIN:-}" in
    ''|*[!A-Za-z0-9.-]*)
        printf 'HR_DOMAIN must be a DNS hostname without a scheme, path, or port\n' >&2
        exit 1
        ;;
esac

KEYCLOAK_API_CLIENT_SECRET="$(read_secret /run/secrets/keycloak_api_client_secret)"
case "$KEYCLOAK_API_CLIENT_SECRET" in
    ''|*[!0-9a-fA-F]*)
        printf 'Keycloak API client secret must contain only hexadecimal characters\n' >&2
        exit 1
        ;;
esac

mkdir -p /opt/keycloak/data/import
sed -e "s/__HR_DOMAIN__/${HR_DOMAIN}/g" \
    -e "s/__HR_KEYCLOAK_API_CLIENT_SECRET__/${KEYCLOAK_API_CLIENT_SECRET}/g" \
    /opt/keycloak/data/import-template/hr-realm.template.json \
    > /opt/keycloak/data/import/hr-realm.json

chown 1000:0 /opt/keycloak/data/import/hr-realm.json
exec su-exec 1000:0 /opt/keycloak/bin/kc.sh "$@"
