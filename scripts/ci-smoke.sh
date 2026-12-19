#!/usr/bin/env bash
# Disposable projects, databases, files and credentials only.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
image=${1:?Usage: bash scripts/ci-smoke.sh IMAGE}
[[ $# == 1 ]]
id=$(openssl rand -hex 12)
source_project="hr-smoke-$id-source"
restore_project="hr-smoke-$id-restore"
scratch=$(mktemp -d "$root/scripts/ci-smoke.XXXXXXXX")
umask 077
stage=initialization
safe=0
project=$source_project
caddy_ip=127.0.0.1
docker_env=(env -i "PATH=$PATH" "HOME=$HOME")
for name in DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG DOCKER_TLS_VERIFY DOCKER_CERT_PATH; do
  if [[ -n ${!name:-} ]]; then docker_env+=("$name=${!name}"); fi
done
docker_clean() { "${docker_env[@]}" docker "$@"; }
compose() {
  "${docker_env[@]}" \
    HR_APP_IMAGE="$image" HR_DOMAIN=hr-test.invalid HR_CADDY_IP="$caddy_ip" \
    HR_HTTP_BIND=127.0.0.1 HR_HTTPS_BIND=127.0.0.1 HR_HTTP_PORT=0 HR_HTTPS_PORT=0 \
    HR_DB_OWNER_SECRET_FILE="$scratch/owner" HR_DB_APP_SECRET_FILE="$scratch/app" \
    HR_KEYCLOAK_DB_SECRET_FILE="$scratch/keycloak-db" HR_KEYCLOAK_ADMIN_SECRET_FILE="$scratch/keycloak-admin" \
    HR_KEYCLOAK_API_CLIENT_SECRET_FILE="$scratch/keycloak-api" HR_KEYCLOAK_IAM_CLIENT_SECRET_FILE="$scratch/keycloak-iam" HR_LOCAL_CA_CERT_FILE="$scratch/$project.crt" \
    docker compose --env-file "$scratch/empty.env" --project-name "$project" \
      -f "$root/compose.yaml" -f "$root/scripts/ci-smoke.compose.yaml" "$@"
}
cleanup() {
  status=$?
  trap - EXIT
  if (( status != 0 )); then printf 'Compose smoke failed during %s (exit %s).\n' "$stage" "$status" >&2; fi
  if (( safe )); then
    for project in "$source_project" "$restore_project"; do
      if ! compose config --format json > "$scratch/$project.cleanup.json" || ! validate_config "$scratch/$project.cleanup.json"; then
        printf 'Refusing cleanup of %s: Compose configuration no longer matches the disposable resources.\n' "$project" >&2
        status=1
        continue
      fi
      for volume in db_data keycloak_db_data uploads caddy_data caddy_config; do
        if ! listed=$(docker_clean volume ls -q --filter "name=^${project}_${volume}$"); then
          printf 'Refusing cleanup of %s: cannot list volumes.\n' "$project" >&2; status=1; continue 2
        fi
        if [[ $'\n'$listed$'\n' == *$'\n'"${project}_${volume}"$'\n'* ]]; then
          if ! labels=$(docker_clean volume inspect "${project}_${volume}" --format '{{index .Labels "com.docker.compose.project"}}:{{index .Labels "com.docker.compose.volume"}}') || [[ $labels != "$project:$volume" ]]; then
            printf 'Refusing cleanup of %s: cannot verify volume %s labels.\n' "$project" "$volume" >&2
            status=1
            continue 2
          fi
        fi
      done
      if ! compose down -v --remove-orphans; then
        printf 'Cleanup failed for %s; remove its disposable resources manually.\n' "$project" >&2
        status=1
      fi
    done
  fi
  rm -f "$scratch/owner" "$scratch/app" "$scratch/keycloak-db" "$scratch/keycloak-admin" "$scratch/keycloak-api" "$scratch/keycloak-iam" \
    "$scratch/empty.env" "$scratch/$source_project.crt" "$scratch/$restore_project.crt" \
    "$scratch/$source_project.json" "$scratch/$restore_project.json" "$scratch/$source_project.cleanup.json" "$scratch/$restore_project.cleanup.json" \
    "$scratch/hr.dump" "$scratch/identity.dump" "$scratch/pdf.tar"
  rmdir "$scratch" || { printf 'Could not remove %s\n' "$scratch" >&2; status=1; }
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
validate_config() {
  python3 -I - "$1" "$project" "$root" "$scratch" <<'PY'
import json, sys
from pathlib import Path
with open(sys.argv[1]) as f:
    config = json.load(f)
project, root, scratch = sys.argv[2:]
expected = {'db_data', 'keycloak_db_data', 'uploads', 'caddy_data', 'caddy_config'}
assert set(config['volumes']) == expected, 'Unexpected volumes'
for name, volume in config['volumes'].items():
    assert volume.get('name') == f'{project}_{name}' and not volume.get('external'), name
    assert not volume.get('driver_opts') and not volume.get('driver'), name
mounts = {
    ('db', '/var/lib/postgresql/data'): 'db_data',
    ('identity-db', '/var/lib/postgresql/data'): 'keycloak_db_data',
    ('app', '/app/uploads'): 'uploads',
    ('caddy', '/data'): 'caddy_data',
    ('caddy', '/config'): 'caddy_config',
}
actual = {(service, mount['target']): mount.get('source')
          for service, spec in config['services'].items()
          for mount in spec.get('volumes', []) if mount['type'] == 'volume'}
assert actual == mounts, f'Unexpected volume mounts: {actual}'
for (service, target), name in mounts.items():
    matches = [m for m in config['services'][service]['volumes'] if m['target'] == target]
    assert len(matches) == 1 and matches[0]['type'] == 'volume' and matches[0]['source'] == name
binds = {
    ('db', '/docker-entrypoint-initdb.d/10-init.sql'): Path(root, 'deploy/init-database.sql'),
    ('keycloak', '/opt/keycloak/bin/local-entrypoint.sh'): Path(root, 'deploy/keycloak-entrypoint.sh'),
    ('keycloak', '/opt/keycloak/data/import-template/hr-realm.template.json'): Path(root, 'deploy/keycloak/hr-realm.template.json'),
    ('app', '/run/certs/local-root.crt'): Path(scratch, f'{project}.crt'),
    ('caddy', '/etc/caddy/Caddyfile'): Path(root, 'tests/browser-smoke-Caddyfile'),
}
actual_binds = {(service, mount['target']): Path(mount['source'])
                for service, spec in config['services'].items()
                for mount in spec.get('volumes', []) if mount['type'] == 'bind' and mount.get('read_only')}
assert actual_binds == binds, f'Unexpected bind mounts: {actual_binds}'
assert sum(len(spec.get('volumes', [])) for spec in config['services'].values()) == len(mounts) + len(binds)
secrets = {'db_owner_password': 'owner', 'db_app_password': 'app', 'keycloak_db_password': 'keycloak-db',
           'keycloak_bootstrap_admin_password': 'keycloak-admin', 'keycloak_api_client_secret': 'keycloak-api', 'keycloak_iam_client_secret': 'keycloak-iam'}
assert set(config['secrets']) == set(secrets)
for name, filename in secrets.items():
    assert config['secrets'][name].get('file') == str(Path(scratch, filename))
PY
}
for name in owner app keycloak-db keycloak-admin keycloak-api keycloak-iam; do
  openssl rand -hex 32 > "$scratch/$name"
  chmod 644 "$scratch/$name"
done
chmod 755 "$scratch"
: > "$scratch/empty.env"
for project in "$source_project" "$restore_project"; do
  : > "$scratch/$project.crt"
  compose config --format json > "$scratch/$project.json"
  validate_config "$scratch/$project.json"
  for volume in db_data keycloak_db_data uploads caddy_data caddy_config; do
    listed=$(docker_clean volume ls -q --filter "name=^${project}_${volume}$")
    if [[ $'\n'$listed$'\n' == *$'\n'"${project}_${volume}"$'\n'* ]]; then
      printf 'Refusing pre-existing volume %s_%s\n' "$project" "$volume" >&2; exit 1
    fi
  done
  for kind in container network volume; do
    case $kind in
      container) existing=$(docker_clean ps -aq --filter "label=com.docker.compose.project=$project") ;;
      network) existing=$(docker_clean network ls -q --filter "label=com.docker.compose.project=$project") ;;
      volume) existing=$(docker_clean volume ls -q --filter "label=com.docker.compose.project=$project") ;;
    esac
    [[ -z $existing ]] || { printf 'Refusing pre-existing %s resources for %s\n' "$kind" "$project" >&2; exit 1; }
  done
done
safe=1

start_caddy() {
  caddy_ip=127.0.0.1
  compose up -d --no-deps caddy
  for attempt in {1..60}; do
    if compose cp caddy:/data/caddy/pki/authorities/local/root.crt "$scratch/$project.crt" >/dev/null 2>&1 && [[ -s $scratch/$project.crt ]]; then break; fi
    sleep 1
  done
  test -s "$scratch/$project.crt"
  chmod 644 "$scratch/$project.crt"
  caddy_ip=$(docker_clean inspect -f "{{(index .NetworkSettings.Networks \"${project}_frontend\").IPAddress}}" "$(compose ps -q caddy)")
  [[ -n $caddy_ip ]]
}
wait_keycloak() {
  compose exec -T keycloak /bin/sh -eu -c '
    password=$(tr -d "\r\n" < /run/secrets/keycloak_bootstrap_admin_password)
    for attempt in $(seq 1 90); do
      if /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080/identity --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$password" >/dev/null 2>&1; then exit 0; fi
      sleep 2
    done
    echo "Keycloak did not become ready" >&2; exit 1
  '
}
check_data() {
  compose exec -T app python -m app.attachment_audit
  [[ $(compose exec -T identity-db psql -X -v ON_ERROR_STOP=1 -U keycloak -d keycloak -tAc "SELECT u.id FROM user_entity u JOIN realm r ON r.id=u.realm_id WHERE u.username='ci-fictional' AND r.name='hr'") == "$subject" ]]
  compose exec -T -e CI_SUBJECT="$subject" app python - <<'PY'
import os
from pathlib import Path
from sqlalchemy import text
from app.database import engine
from app.keycloak_admin import lookup_identity
from app.keycloak_security import operate
with engine.connect() as conn:
    assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261213_08"
    row = conn.execute(text("""SELECT a.identity_issuer, a.identity_uid, t.stored_filename
        FROM accounts a JOIN employees e ON e.id=a.employee_id
        JOIN leave_requests l ON l.employee_id=e.id JOIN attachments t ON t.leave_id=l.id
        WHERE a.email = :email AND e.email = :email AND l.leave_type = :kind"""),
        {"email": "ci@example.test", "kind": "SICK"}).one()
    assert row == ("https://hr-test.invalid/identity/realms/hr", os.environ["CI_SUBJECT"], "11111111111141118111111111111111.pdf")
    assert conn.execute(text("SELECT has_schema_privilege('hr_app', 'public', 'CREATE')")).scalar_one() is False
    assert conn.execute(text("SELECT current_user")).scalar_one() == "hr_app"
    flags = conn.execute(text("SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
    assert not any(flags), flags
    assert conn.execute(text("SELECT pg_has_role(current_user, 'hr_owner', 'MEMBER')")).scalar_one() is False
    assert conn.execute(text(
        "SELECT has_table_privilege(current_user, 'public.leave_requests', 'TRUNCATE')"
    )).scalar_one() is False

assert Path("/app/uploads/11111111111141118111111111111111.pdf").read_bytes() == b"%PDF-fictional-ci\n"
assert lookup_identity(os.environ["CI_SUBJECT"])["username"] == "ci-fictional"
assert isinstance(operate(os.environ["CI_SUBJECT"], "ci@example.test", "sessions"), list)
PY
}
check_services() {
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
  timeout 30 "${docker_env[@]}" docker exec "$(compose ps -q app)" python -m app.readiness
  compose exec -T app python -c 'from zoneinfo import ZoneInfo; ZoneInfo("Europe/Warsaw")'
  # Parse both actual deployment configurations with the built Caddy binary.
  compose exec -T caddy caddy adapt --config - --adapter caddyfile < "$root/deploy/Caddyfile" >/dev/null
  compose exec -T caddy caddy adapt --config - --adapter caddyfile < "$root/deploy/Caddyfile.remote" >/dev/null
  for service in db identity-db keycloak app; do
    [[ -z $(docker_clean port "$(compose ps -q "$service")") ]] || { printf 'Unexpected published port: %s\n' "$service" >&2; return 1; }
  done
  for network in database identity_database; do
    [[ $(docker_clean network inspect -f '{{.Internal}}' "${project}_${network}") == true ]]
  done
  for service in db identity-db; do
    network=database
    if [[ $service == identity-db ]]; then network=identity_database; fi
    [[ $(docker_clean inspect -f '{{range $name, $value := .NetworkSettings.Networks}}{{$name}}{{end}}' "$(compose ps -q "$service")") == "${project}_${network}" ]]
  done
  local port
  port=$(compose port caddy 443)
  port=${port##*:}
  curl --noproxy '*' --fail --silent --show-error --cacert "$scratch/$project.crt" \
    --resolve "hr-test.invalid:$port:127.0.0.1" "https://hr-test.invalid:$port/health" >/dev/null
  local headers path code
  headers=$(curl --noproxy '*' --fail --silent --show-error --cacert "$scratch/$project.crt" \
    --resolve "hr-test.invalid:$port:127.0.0.1" -D - -o /dev/null "https://hr-test.invalid:$port/portal")
  grep -qi '^content-security-policy:' <<< "$headers"
  grep -qi '^x-content-type-options: nosniff' <<< "$headers"
  grep -qi '^x-frame-options: DENY' <<< "$headers"
  for path in docs redoc openapi.json; do
    code=$(curl --noproxy '*' --silent --show-error --cacert "$scratch/$project.crt" \
      --resolve "hr-test.invalid:$port:127.0.0.1" -o /dev/null -w '%{http_code}' "https://hr-test.invalid:$port/$path")
    [[ $code == 404 ]]
  done
  curl --noproxy '*' --fail --silent --show-error --cacert "$scratch/$project.crt" \
    --resolve "hr-test.invalid:$port:127.0.0.1" "https://hr-test.invalid:$port/identity/realms/hr/.well-known/openid-configuration" >/dev/null
}

project=$source_project
stage='source startup and migration'
start_caddy
compose up -d --wait db identity-db
compose run --rm --no-deps -v "$scratch/owner:/run/secrets/migration_password:ro" \
  -e HR_DATABASE_USER=hr_owner -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password app alembic upgrade head
compose up -d --no-deps keycloak
compose exec -T keycloak /bin/sh -eu < deploy/keycloak/configure-api-client.sh
python3 deploy/keycloak/configure-mfa.py "${docker_env[@]}" docker exec -i "$(compose ps -q keycloak)" /opt/keycloak/bin/kcadm.sh
compose exec -T keycloak /opt/keycloak/bin/kcadm.sh create users -r hr -s username=ci-fictional -s enabled=true -s email=ci@example.test >/dev/null
subject=$(compose exec -T identity-db psql -X -v ON_ERROR_STOP=1 -U keycloak -d keycloak -tAc "SELECT u.id FROM user_entity u JOIN realm r ON r.id=u.realm_id WHERE u.username='ci-fictional' AND r.name='hr'")
subject_pattern='^[0-9a-fA-F-]{36}$'
[[ $subject =~ $subject_pattern ]]
compose exec -T db psql -X -v ON_ERROR_STOP=1 -U hr_owner -d hr -v subject="$subject" <<'SQL'
INSERT INTO employees (first_name, last_name, email) VALUES ('CI', 'Fictional', 'ci@example.test');
INSERT INTO accounts (email, identity_issuer, identity_uid, role, employee_id, is_active)
SELECT email, 'https://hr-test.invalid/identity/realms/hr', :'subject', 'EMPLOYEE', id, true FROM employees WHERE email='ci@example.test';
INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, status, created_at)
SELECT id, 'SICK', '2026-01-01', '2026-01-02', 'PENDING', '2026-01-01' FROM employees WHERE email='ci@example.test';
INSERT INTO attachments (leave_id, original_filename, stored_filename, uploaded_at)
SELECT id, 'fictional.pdf', '11111111111141118111111111111111.pdf', '2026-01-01' FROM leave_requests WHERE employee_id=(SELECT id FROM employees WHERE email='ci@example.test');
SQL
compose up -d --no-deps --wait app
compose exec -T app python -c '
import errno, os
from pathlib import Path
assert os.getuid() == 10001
status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
assert int(status["CapEff"], 16) == 0
assert int(status["NoNewPrivs"]) == 1
Path("/app/uploads/11111111111141118111111111111111.pdf").write_bytes(b"%PDF-fictional-ci\n")
try:
    Path("/app/app/ci-must-not-write").write_text("unexpected")
except OSError as exc:
    assert exc.errno in (errno.EROFS, errno.EACCES), exc
else:
    raise AssertionError("Application source must not be writable")
'
check_services
check_data

stage='recreate source databases and services'
compose stop app keycloak
compose up -d --no-deps --force-recreate --wait db identity-db
compose up -d --no-deps keycloak
wait_keycloak
compose up -d --no-deps --wait app
check_services
check_data

stage='quiesced matched backup'
compose stop app keycloak
compose exec -T db pg_dump -U hr_owner -d hr -Fc > "$scratch/hr.dump"
compose exec -T identity-db pg_dump -U keycloak -d keycloak -Fc > "$scratch/identity.dump"
compose run -T --rm --no-deps app tar -cf - -C /app/uploads 11111111111141118111111111111111.pdf > "$scratch/pdf.tar"
test -s "$scratch/hr.dump" && test -s "$scratch/identity.dump" && test -s "$scratch/pdf.tar"

stage='isolated restore'
project=$restore_project
start_caddy
compose up -d --wait db identity-db
compose exec -T db pg_restore --exit-on-error --clean --if-exists -U hr_owner -d hr < "$scratch/hr.dump"
compose exec -T identity-db pg_restore --exit-on-error --clean --if-exists -U keycloak -d keycloak < "$scratch/identity.dump"
compose run -T --rm --no-deps app tar -xf - -C /app/uploads < "$scratch/pdf.tar"
compose up -d --no-deps keycloak
wait_keycloak
compose up -d --no-deps --wait app
check_services
check_data
stage='secret-free logs'
for project in "$source_project" "$restore_project"; do
  logs=$(compose logs --no-color)
  for name in owner app keycloak-db keycloak-admin keycloak-api; do
    secret=$(<"$scratch/$name")
    [[ $logs != *"$secret"* ]] || { echo 'Credentials leaked into container logs' >&2; exit 1; }
  done
done
stage=complete
echo 'Compose smoke passed: private ports, restricted runtime, both databases and linked PDF persistence and isolated matched restore.'
