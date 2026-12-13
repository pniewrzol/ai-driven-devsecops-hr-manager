#!/usr/bin/env bash
# First-time bootstrap and idempotent restart of a LOCAL disposable demo.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
umask 077
die() { printf 'BŁĄD: %s\n' "$*" >&2; exit 1; }
log() { printf '\n==> %s\n' "$*"; }
for cmd in docker python3 openssl setfacl git; do command -v "$cmd" >/dev/null || die "Brak: $cmd"; done
docker compose version >/dev/null || die "Wymagany Docker Compose v2."
[[ -f .env ]] || cp .env.example .env
python3 - <<'PY'
from pathlib import Path
lines = Path(".env").read_text().splitlines()
env = dict(x.split("=", 1) for x in lines if x and not x.lstrip().startswith("#") and "=" in x)
expected = {"HR_DOMAIN": "hr.localhost", "HR_HTTP_BIND": "127.0.0.1",
            "HR_HTTPS_BIND": "127.0.0.1", "HR_HTTP_PORT": "80", "HR_HTTPS_PORT": "443"}
for key, value in expected.items():
    if env.get(key) != value:
        raise SystemExit(f"BŁĄD: {key} musi wynosić {value!r} (wyłącznie lokalne demo).")
PY
export COMPOSE_PROJECT_NAME="$(basename "$PWD")"
if [[ -n "${HR_DEMO_PROJECT_OVERRIDE:-}" ]]; then
    export COMPOSE_PROJECT_NAME="$HR_DEMO_PROJECT_OVERRIDE"
fi
case "$COMPOSE_PROJECT_NAME" in
  ai-driven-devsecops-hr-manager|hr-calendar-test) ;;
  *) die "Niedozwolona nazwa projektu Compose ($COMPOSE_PROJECT_NAME)." ;;
esac
export COMPOSE_FILE=compose.demo.yaml
if [[ -z "${HR_IMAGE_TAG:-}" ]]; then export HR_IMAGE_TAG="$(git rev-parse --verify HEAD)"; fi
[[ "$HR_IMAGE_TAG" =~ ^[0-9a-f]{40}$ ]] || die "HR_IMAGE_TAG musi być pełnym 40-znakowym SHA."
python3 - "$HR_IMAGE_TAG" <<'PY'
from pathlib import Path
import sys
path = Path(".env")
tag = sys.argv[1]
lines = path.read_text(encoding="utf-8").splitlines()
updated = []
seen = False
for line in lines:
    if line.startswith("HR_IMAGE_TAG="):
        updated.append("HR_IMAGE_TAG=" + tag)
        seen = True
    else:
        updated.append(line)
if not seen:
    updated.append("HR_IMAGE_TAG=" + tag)
path.write_text("\n".join(updated) + "\n", encoding="utf-8")
PY
compose() { docker compose "$@"; }
log "Weryfikacja Compose GHCR"
compose config --quiet
compose config --format json | python3 scripts/validate_frontend_ipam.py || die "Niepoprawne IPAM frontend. Sprawdź .env."
compose config --format json | python3 -c '
import json,sys
c=json.load(sys.stdin)
assert set(c["services"])=={"app","db","identity-db","keycloak","caddy"}
assert all("build" not in v and v.get("pull_policy")=="always" for v in c["services"].values())
assert all(p["host_ip"]=="127.0.0.1" for p in c["services"]["caddy"]["ports"])
' || die "Niebezpieczna lub niepoprawna konfiguracja Compose."
log "Sekrety lokalne"
sh ./scripts/create-local-secrets.sh
# Keep secrets 0600 for the operator. FastAPI runs as UID 10001 and needs
# explicit access to its bind-mounted files. Keycloak reads secrets only in
# its root bootstrap entrypoint and immediately drops to UID 1000.
setfacl -m u:10001:r deploy/secrets/hr-db-app-password deploy/secrets/keycloak-api-client-secret deploy/secrets/keycloak-iam-client-secret deploy/secrets/hr-db-owner-password
log "Pobieranie czterech wersjonowanych obrazów GHCR"
compose pull app db identity-db keycloak caddy || die "GHCR niedostępny, brak pakietów lub wymagane docker login ghcr.io."
log "Lokalny certyfikat Caddy"
compose up -d caddy
mkdir -p deploy/local-ca
ok=false
for attempt in $(seq 1 50); do
  if compose cp caddy:/data/caddy/pki/authorities/local/root.crt deploy/local-ca/root.crt >/dev/null 2>&1 &&
     [[ -s deploy/local-ca/root.crt ]]; then ok=true; break; fi
  sleep 2
done
[[ "$ok" == true ]] || die "Caddy nie wygenerował CA."
chmod 644 deploy/local-ca/root.crt
log "PostgreSQL HR i Keycloak"
if ! compose up -d --wait db identity-db; then
  printf '\n=== LOGI POSTGRESQL PO NIEUDANYM STARCIE ===\n' >&2
  compose logs --no-color --tail=160 db identity-db >&2 || true
  die "PostgreSQL nie osiągnął stanu healthy. Logi wypisano powyżej."
fi
log "Rola hr_app i ograniczone uprawnienia"
compose exec -T db sh -eu -c '
app_password=$(cat /run/secrets/db_app_password)
export PGPASSWORD="$(cat /run/secrets/db_owner_password)"
psql -h 127.0.0.1 -U hr_owner -d hr -v ON_ERROR_STOP=1 \
  -v app_password="$app_password" <<'\''SQL'\''
SELECT format('\''CREATE ROLE hr_app LOGIN PASSWORD %L'\'', :'\''app_password'\'')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='\''hr_app'\'') \gexec
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE hr TO hr_app;
GRANT USAGE ON SCHEMA public TO hr_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hr_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO hr_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hr_owner IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO hr_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO hr_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO hr_app;
SQL
' || die "Nie można skonfigurować hr_app. Nie zmieniono hasła istniejącej roli."
table_count=$(compose exec -T db psql -X -U hr_owner -d hr -tAc \
  "SELECT COUNT(*) FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version';" | tr -d '[:space:]')
[[ "$table_count" =~ ^[0-9]+$ ]] || die "Nie można sprawdzić schematu."
if [[ "$table_count" -eq 0 ]]; then
  log "Jednorazowa migracja nowej, pustej bazy"
  compose run --rm --no-deps \
    -v "$PWD/deploy/secrets/hr-db-owner-password:/run/secrets/migration_password:ro" \
    -e HR_DATABASE_USER=hr_owner -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password \
    app alembic upgrade head || die "Migracja nieudana — nie kasuj wolumenów."
else
  log "Istniejąca baza — automatyczne migracje zablokowane"
fi
version=$(compose exec -T db psql -X -U hr_owner -d hr -tAc \
  'SELECT version_num FROM alembic_version;' | tr -d '[:space:]') || die "Brak wersji Alembic."
[[ "$version" == 20261213_08 ]] || die "Nieznana wersja schematu: $version; wymagany backup i ręczna migracja."
log "Keycloak"
if ! compose up -d --wait keycloak; then
  printf '\n=== LOGI KEYCLOAK PO NIEUDANYM STARCIE ===\n' >&2
  compose logs --no-color --tail=200 keycloak identity-db >&2 || true
  die "Keycloak nie osiągnął stanu healthy. Logi wypisano powyżej."
fi
if ! sh scripts/configure-keycloak-client.sh; then
  printf '\n=== LOGI KEYCLOAK PO BŁĘDZIE KONFIGURACJI ===\n' >&2
  compose logs --no-color --tail=200 keycloak identity-db >&2 || true
  die "Błąd konfiguracji klienta Keycloak."
fi
log "Aplikacja"
compose up -d --force-recreate app
compose exec -T app python -c '
from sqlalchemy import text
from app.database import engine
with engine.connect() as conn:
    assert conn.execute(text("SELECT 1")).scalar_one()==1
' || die "Aplikacja nie łączy się z bazą. Zweryfikuj hasło istniejącego hr_app."
log "Dane demonstracyjne"
count=$(compose exec -T db psql -X -U hr_owner -d hr -tAc \
  'SELECT count(*) FROM accounts;' | tr -d '[:space:]')
if [[ "$count" == "0" ]]; then
  [[ ! -e deploy/secrets/demo-credentials.csv ]] || die "Istnieje plik demo-credentials.csv, ale baza jest pusta — odmowa nadpisania."
  python3 scripts/provision_demo.py --check
  python3 scripts/provision_demo.py --apply
elif [[ "$count" == "19" && -f deploy/secrets/demo-credentials.csv ]]; then
  complete=$(compose exec -T db psql -X -U hr_owner -d hr -tAc '
    SELECT (
      (SELECT count(*) FROM employees) = 18 AND
      (SELECT count(*) FROM leave_requests) = 96 AND
      (SELECT count(*) FROM leave_requests WHERE leave_type = '\''REMOTE_WORK'\'') = 15 AND
      (SELECT count(*) FROM attachments) = 30 AND
      (SELECT count(*) FROM extra_days_off) = 3 AND
      (SELECT count(*) FROM leave_entitlements) = 8 AND
      (SELECT count(*) FROM accounts WHERE identity_uid IS NOT NULL AND identity_issuer = '\''https://hr.localhost/identity/realms/hr'\'') = 19
    );' | tr -d '[:space:]')
  [[ "$complete" == "t" ]] || die "Istniejące dane nie odpowiadają pełnemu zestawowi demo. Nie modyfikuję ich."
  log "Istniejący kompletny zestaw demonstracyjny: importer pominięty"
else
  die "W bazie jest $count kont i brak bezpiecznego scenariusza importu. Nie zmieniono danych."
fi
compose ps
printf '\nPortal: https://hr.localhost/portal\nHasła: deploy/secrets/demo-credentials.csv\nCA: deploy/local-ca/root.crt\n'
