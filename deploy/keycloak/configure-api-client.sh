#!/bin/sh
set -eu

kcadm=/opt/keycloak/bin/kcadm.sh
admin_password=$(tr -d "\r\n" < /run/secrets/keycloak_bootstrap_admin_password)
api_secret=$(tr -d "\r\n" < /run/secrets/keycloak_api_client_secret)
ready=false

if [ -z "$admin_password" ] || [ -z "$api_secret" ]; then
    printf "Required Keycloak setup secret is empty\n" >&2
    exit 1
fi

attempt=1
while [ "$attempt" -le 60 ]; do
    if "$kcadm" config credentials \
        --server http://localhost:8080/identity \
        --realm master \
        --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
        --password "$admin_password" >/dev/null 2>&1; then
        ready=true
        break
    fi
    sleep 2
    attempt=$((attempt + 1))
done
if [ "$ready" != true ]; then
    printf "Keycloak did not become ready for operator setup\n" >&2
    exit 1
fi

client_id=$("$kcadm" get clients -r hr -q clientId=hr-api --fields id --format csv --noquotes)
if [ -z "$client_id" ]; then
    printf "Keycloak HR API client was not found\n" >&2
    exit 1
fi
if ! "$kcadm" update "clients/$client_id" -r hr -s "secret=$api_secret" >/dev/null 2>&1; then
    printf "Could not set the Keycloak API client secret\n" >&2
    exit 1
fi
# Keycloak 26.8.2 checks the admin API scope and its audience before user roles.
scopes=$("$kcadm" get client-scopes -r hr --fields id,name --format csv --noquotes)
admin_scope=$(printf '%s\n' "$scopes" | awk -F, '$2 == "kc-admin-api" {print $1}')
if [ -z "$admin_scope" ]; then
    echo "Required kc-admin-api client scope was not found" >&2
    exit 1
fi
"$kcadm" update "clients/$client_id/default-client-scopes/$admin_scope" -r hr --no-merge
if ! "$kcadm" add-roles -r hr --uusername service-account-hr-api \
    --cclientid realm-management --rolename view-users >/dev/null 2>&1; then
    printf "Could not grant the API service account its read-only user lookup role\n" >&2
    exit 1
fi
printf "Configured the HR API client with read-only Keycloak user lookup access.\n"
