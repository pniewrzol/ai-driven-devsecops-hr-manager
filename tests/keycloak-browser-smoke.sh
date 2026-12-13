#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
project="browser-smoke-$(date +%s)-$$-$(openssl rand -hex 4)"
scratch=$(mktemp -d "$root/tests/browser-smoke.XXXXXXXX")
export COMPOSE_PROJECT_NAME="$project"
export COMPOSE_FILE="$root/compose.yaml:$root/tests/keycloak-browser.compose.yaml"
export HR_DOMAIN=hr-test.invalid HR_APP_IMAGE="$project:local"
export HR_DB_OWNER_SECRET_FILE="$scratch/owner" HR_DB_APP_SECRET_FILE="$scratch/app"
export HR_KEYCLOAK_DB_SECRET_FILE="$scratch/keycloak-db"
export HR_KEYCLOAK_ADMIN_SECRET_FILE="$scratch/keycloak-admin"
export HR_KEYCLOAK_API_CLIENT_SECRET_FILE="$scratch/keycloak-api"
export HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE="$scratch/keycloak-iam"
export BROWSER_USER_PASSWORD_FILE="$scratch/user"
export HR_LOCAL_CA_CERT_FILE="$scratch/root.crt"
export HR_CADDY_IP=127.0.0.1
compose=(docker compose)
stage=initialization
cleanup() {
  status=$?
  trap - EXIT
  if (( status != 0 )); then printf 'Browser smoke failed during %s (exit %s).\n' "$stage" "$status" >&2; fi
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || printf 'Could not remove project %s; clean it up manually.\n' "$project" >&2
  docker image rm "$HR_APP_IMAGE" >/dev/null 2>&1 || true
  docker image rm "${project}-verifier:latest" >/dev/null 2>&1 || true
  rm -f "$HR_DB_OWNER_SECRET_FILE" "$HR_DB_APP_SECRET_FILE" "$HR_KEYCLOAK_DB_SECRET_FILE" "$HR_KEYCLOAK_ADMIN_SECRET_FILE" "$HR_KEYCLOAK_API_CLIENT_SECRET_FILE" "$HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE" "$BROWSER_USER_PASSWORD_FILE" "$HR_LOCAL_CA_CERT_FILE"
  rmdir "$scratch" 2>/dev/null || true
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
umask 077
for file in "$HR_DB_OWNER_SECRET_FILE" "$HR_DB_APP_SECRET_FILE" "$HR_KEYCLOAK_DB_SECRET_FILE" "$HR_KEYCLOAK_ADMIN_SECRET_FILE" "$HR_KEYCLOAK_API_CLIENT_SECRET_FILE" "$HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE"; do
  openssl rand -hex 32 > "$file"
done
printf 'Aa1!%s\n' "$(openssl rand -hex 24)" > "$BROWSER_USER_PASSWORD_FILE"
chmod 644 "$HR_DB_OWNER_SECRET_FILE" "$HR_DB_APP_SECRET_FILE" "$HR_KEYCLOAK_DB_SECRET_FILE" "$HR_KEYCLOAK_ADMIN_SECRET_FILE" "$HR_KEYCLOAK_API_CLIENT_SECRET_FILE" "$HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE" "$BROWSER_USER_PASSWORD_FILE"

stage='deployment image builds'
"${compose[@]}" build app db keycloak caddy

stage='Caddy and isolated CA'
"${compose[@]}" up -d --no-deps caddy
for attempt in {1..60}; do
  if "${compose[@]}" exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > "$HR_LOCAL_CA_CERT_FILE" 2>/dev/null && [[ -s "$HR_LOCAL_CA_CERT_FILE" ]]; then break; fi
  sleep 1
done
if [[ ! -s "$HR_LOCAL_CA_CERT_FILE" ]]; then
  "${compose[@]}" logs --tail 20 caddy >&2
  exit 1
fi
chmod 644 "$HR_LOCAL_CA_CERT_FILE"
export HR_CADDY_IP=$(docker inspect -f "{{(index .NetworkSettings.Networks \"${project}_frontend\").IPAddress}}" "$("${compose[@]}" ps -q caddy)")
test -n "$HR_CADDY_IP"

stage='database secret mount verification'
for service in db identity-db; do
  if ! "${compose[@]}" run --rm --no-deps --entrypoint /bin/sh "$service" -ec 'test -s "$POSTGRES_PASSWORD_FILE"'; then
    printf 'Generated database secret is not readable inside %s.\n' "$service" >&2
    exit 1
  fi
done
stage='database startup'
if ! "${compose[@]}" up -d --wait db identity-db; then
  "${compose[@]}" logs --tail 20 db identity-db >&2
  exit 1
fi
stage='owner migrations'
"${compose[@]}" run --rm --no-deps -v "$HR_DB_OWNER_SECRET_FILE:/run/secrets/migration_password:ro" \
  -e HR_DATABASE_USER=hr_owner -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password app alembic upgrade head
stage='Keycloak provisioning'
"${compose[@]}" up -d keycloak
"${compose[@]}" exec -T keycloak /bin/sh -eu < deploy/keycloak/configure-api-client.sh
"${compose[@]}" exec -T keycloak /bin/sh -eu -c '
  kcadm=/opt/keycloak/bin/kcadm.sh
  "$kcadm" update realms/hr -s accessTokenLifespan=45 >/dev/null 2>&1
  "$kcadm" create users -r hr -s username=browser-fictional -s enabled=true -s email=browser@example.test -s emailVerified=true -s firstName=Browser -s lastName=Fictional >/dev/null 2>&1
  password=$(tr -d "\r\n" < /run/secrets/browser_user_password)
  "$kcadm" set-password -r hr --username browser-fictional --new-password "$password" >/dev/null 2>&1
'
stage='existing-realm MFA migration'
python3 tests/check_keycloak_migration.py
subject=$("${compose[@]}" exec -T keycloak /opt/keycloak/bin/kcadm.sh get users -r hr -q username=browser-fictional -q exact=true --fields id | sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
[[ "$subject" =~ ^[0-9a-fA-F-]{36}$ ]]
"${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U hr_owner -d hr -v subject="$subject" <<'SQL'
INSERT INTO employees (first_name, last_name, email) VALUES ('Browser', 'Fictional', 'browser@example.test');
INSERT INTO accounts (email, identity_issuer, identity_uid, role, employee_id, is_active)
SELECT 'browser@example.test', 'https://hr-test.invalid/identity/realms/hr', :'subject', 'EMPLOYEE', id, true FROM employees WHERE email='browser@example.test';
SQL
stage='manager and administrator test accounts'
for role_name in manager admin; do
  "${compose[@]}" exec -T keycloak /bin/sh -eu -c '
    role_name="$1"
    kcadm=/opt/keycloak/bin/kcadm.sh
    "$kcadm" create users -r hr -s "username=browser-$role_name" -s enabled=true -s "email=$role_name@example.test" -s emailVerified=true -s "firstName=Browser" -s "lastName=$role_name" >/dev/null 2>&1
    password=$(tr -d "\r\n" < /run/secrets/browser_user_password)
    "$kcadm" set-password -r hr --username "browser-$role_name" --new-password "$password" >/dev/null 2>&1
  ' sh "$role_name"
  subject=$("${compose[@]}" exec -T keycloak /opt/keycloak/bin/kcadm.sh get users -r hr -q "username=browser-$role_name" -q exact=true --fields id | sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
  [[ "$subject" =~ ^[0-9a-fA-F-]{36}$ ]]
  role_upper=$(printf '%s' "$role_name" | tr '[:lower:]' '[:upper:]')
  "${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U hr_owner -d hr -v subject="$subject" -v role_name="$role_name" -v role_upper="$role_upper" <<'SQL'
INSERT INTO employees (first_name, last_name, email) VALUES ('Browser', :'role_name', :'role_name' || '@example.test');
INSERT INTO accounts (email, identity_issuer, identity_uid, role, employee_id, is_active)
SELECT :'role_name' || '@example.test', 'https://hr-test.invalid/identity/realms/hr', :'subject', :'role_upper', id, true FROM employees WHERE email=:'role_name' || '@example.test';
SQL
done
"${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U hr_owner -d hr <<'SQL'
UPDATE employees SET manager_account_id = (SELECT id FROM accounts WHERE email='manager@example.test') WHERE email='browser@example.test';
SQL
stage='application startup'
"${compose[@]}" up -d --no-deps app
for service in caddy db identity-db keycloak app; do
  if [[ -n $(docker port "$("${compose[@]}" ps -q "$service")") ]]; then
    printf 'Unexpected published port on %s\n' "$service" >&2; exit 1
  fi
done
stage='live Keycloak token and revocation verification'
"${compose[@]}" build verifier
"${compose[@]}" run --rm --no-deps verifier
stage='Chromium end-to-end test'
"${compose[@]}" run --rm --no-deps browser
stage=complete
printf 'Isolated Keycloak browser smoke passed.\n'
