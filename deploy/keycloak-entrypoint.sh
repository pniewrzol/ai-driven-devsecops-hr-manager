#!/bin/sh
set -eu

if [ "$(id -u)" -ne 1000 ]; then
    printf 'Keycloak entrypoint must run as UID 1000\n' >&2
    exit 1
fi
umask 077

read_secret() {
    # BusyBox test -r can ignore named POSIX ACLs. Let the kernel check
    # access by opening the file; callers capture or discard the value.
    if ! tr -d '\r\n' < "$1"; then
        printf 'Required secret file is not readable: %s\n' "$1" >&2
        return 1
    fi
}

KC_DB_PASSWORD="$(read_secret /run/secrets/keycloak_db_password)"
if [ -z "$KC_DB_PASSWORD" ]; then
    printf 'Keycloak database password file is empty\n' >&2
    exit 1
fi
export KC_DB_PASSWORD

KC_BOOTSTRAP_ADMIN_PASSWORD="$(read_secret /run/secrets/keycloak_bootstrap_admin_password)"
if [ -z "$KC_BOOTSTRAP_ADMIN_PASSWORD" ]; then
    printf 'Keycloak bootstrap administrator password file is empty\n' >&2
    exit 1
fi
export KC_BOOTSTRAP_ADMIN_PASSWORD
# Required by the post-start IAM client configuration; fail before startup if unreadable.
read_secret /run/secrets/keycloak_iam_client_secret >/dev/null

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

chmod 600 /opt/keycloak/data/import/hr-realm.json
exec /opt/keycloak/bin/kc.sh "$@"
