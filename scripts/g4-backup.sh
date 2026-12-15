#!/usr/bin/env bash
# Requires operator-controlled maintenance: all access and external writers disabled.
# Output is sensitive plaintext; use an encrypted filesystem and copy off-host.
set -Eeuo pipefail
umask 077
die() { echo "Backup refused: $*" >&2; exit 1; }
[[ $# == 3 && $3 == --confirm-offline ]] || die 'usage: bash g4-backup.sh DEPLOYMENT_DIR NEW_BACKUP_DIR --confirm-offline'
cd "$1"
root=$(pwd -P)
dest=$(realpath -m "$2")
[[ "$dest" != "$root" && "$dest" != "$root/"* ]] || die 'backup must be outside checkout'
[[ -f .env && -f compose.remote-demo.yaml ]] || die 'existing deployment required'
[[ ! -e "$dest" ]] || die 'destination already exists'
for tool in docker git python3 tar sha256sum flock; do command -v "$tool" >/dev/null || die "missing $tool"; done
# Refuse ambient settings that could select another daemon or secret path.
while IFS= read -r name; do
  case "$name" in HR_*|COMPOSE_*|DOCKER_HOST|DOCKER_CONTEXT) die "unset ambient variable $name";; esac
done < <(compgen -e)
[[ "$(docker context show)" == default ]] || die 'default local Docker context required'
exec 9>"$root/.git/g4-operations.lock"
flock -n 9 || die 'another G4 operation is running'
project=hr-manager-remote-demo
compose() { docker compose --env-file .env -p "$project" -f compose.remote-demo.yaml "$@"; }
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || die 'tracked checkout is dirty'
# Require the known existing stack, volume layout and local configuration paths.
compose config --format json | python3 -c '
import json,sys,pathlib
c=json.load(sys.stdin)
root=pathlib.Path.cwd()
assert set(c["services"])=={"app","db","identity-db","keycloak","caddy"}
assert set(c["volumes"])=={"uploads","db_data","keycloak_db_data","caddy_data","caddy_config"}
for item in c["secrets"].values():
    p=pathlib.Path(item["file"]).resolve(strict=True)
    assert p.is_relative_to(root/"deploy/secrets") and p.is_file()
for svc in c["services"].values():
    for m in svc.get("volumes",[]):
        if m["type"]=="bind":
            assert pathlib.Path(m["source"]).resolve(strict=True).is_relative_to(root/"deploy")
' || die 'unexpected service, volume or configuration layout'
declare -A ids images
for svc in app db identity-db keycloak caddy; do
  ids[$svc]=$(compose ps -q "$svc")
  [[ -n "${ids[$svc]}" && "${ids[$svc]}" != *$'\n'* ]] || die "$svc must be running exactly once"
  images[$svc]=$(docker inspect --format '{{.Image}}' "${ids[$svc]}")
done
mkdir -m 700 -- "$dest"
trap 'echo "Backup incomplete; keep portal offline and inspect $dest. Do not use this copy for restore." >&2' ERR
git rev-parse HEAD > "$dest/revision"
for svc in app db identity-db keycloak caddy; do
  printf '%s %s\n' "$svc" "${images[$svc]}"
done > "$dest/images.txt"
# Preserve images by exact ID, even if the registry later removes the old tags.
docker image save "${images[app]}" "${images[db]}" "${images[identity-db]}" "${images[keycloak]}" "${images[caddy]}" > "$dest/images.tar"
# Stop all writers and the origin. Do not auto-restart after success or failure.
compose stop app keycloak caddy
for svc in app keycloak caddy; do
  [[ "$(docker inspect --format '{{.State.Running}}' "${ids[$svc]}")" == false ]] || die "$svc still running"
done
compose exec -T db pg_dump -U hr_owner -d hr -Fc > "$dest/hr.dump"
compose exec -T db pg_dumpall -U hr_owner --globals-only > "$dest/hr-globals.sql"
compose exec -T identity-db pg_dump -U keycloak -d keycloak -Fc > "$dest/identity.dump"
compose exec -T identity-db pg_dumpall -U keycloak --globals-only > "$dest/identity-globals.sql"
compose exec -T db psql -X -U hr_owner -d hr -v ON_ERROR_STOP=1 -tAc 'SELECT version_num FROM alembic_version;' > "$dest/schema"
# Read stopped containers' volumes without starting application or pulling images.
docker cp "${ids[app]}:/app/uploads/." - > "$dest/uploads.tar"
docker cp "${ids[caddy]}:/data/." - > "$dest/caddy-data.tar"
docker cp "${ids[caddy]}:/config/." - > "$dest/caddy-config.tar"
# GNU tar preserves operator ACLs and modes for secrets and CA.
tar --acls --xattrs --numeric-owner -cf "$dest/config.tar" .env compose.remote-demo.yaml deploy
for dump in hr identity; do
  svc=db; [[ "$dump" != identity ]] || svc=identity-db
  compose exec -T "$svc" pg_restore --list < "$dest/$dump.dump" > "$dest/$dump.toc"
done
for archive in images uploads caddy-data caddy-config config; do
  tar -tf "$dest/$archive.tar" >/dev/null
done
(
  cd "$dest"
  sha256sum revision images.txt images.tar hr.dump hr-globals.sql identity.dump identity-globals.sql schema uploads.tar caddy-data.tar caddy-config.tar config.tar hr.toc identity.toc > SHA256SUMS
  sha256sum -c SHA256SUMS
  printf 'capture complete; restore not tested\n' > CAPTURE_COMPLETE
)
trap - ERR
echo "Capture complete. Services remain stopped; encrypt/copy off-host and test isolated restore before update."
