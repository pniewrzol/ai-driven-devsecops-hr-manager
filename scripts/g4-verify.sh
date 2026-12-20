#!/usr/bin/env bash
# Read-only post-deployment checks against approved manifest and effective Compose.
set -euo pipefail
[[ $# == 4 ]] || { echo 'usage: g4-verify.sh DEPLOYMENT MANIFEST SHA OVERRIDE' >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
manifest=$(realpath "$2")
revision=$3
override=$(realpath "$4")
source "$here/g4-common.sh"
g4_init "$1"
[[ "$(git rev-parse HEAD)" == "$revision" ]]
[[ -f .g4-images.json ]] && cmp -s .g4-images.json "$override" || g4_die 'approved override must match persistent .g4-images.json'
compose config --quiet
containers=()
for svc in app db identity-db keycloak caddy; do
  id=$(compose ps -q "$svc")
  [[ -n "$id" && "$id" != *$'\n'* ]]
  containers+=("$svc" "$id")
done
python3 - "$manifest" "$override" "$here" "$revision" "${containers[@]}" <<'PY'
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from g4_release import load_manifest, validate_override, check_images, check_container
images = load_manifest(Path(sys.argv[1]), sys.argv[4])
validate_override(images, Path(sys.argv[2]))
local_ids = check_images(images)
for service, container_id in zip(sys.argv[5::2], sys.argv[6::2], strict=True):
    result = subprocess.run(["docker", "inspect", "--type", "container", container_id],
                            check=True, capture_output=True, text=True)
    row, = json.loads(result.stdout)
    check_container(service, row, images, local_ids)
PY
[[ "$(compose exec -T app id -u)" == 10001 ]]
[[ "$(compose exec -T db psql -X -U hr_owner -d hr -v ON_ERROR_STOP=1 -tAc 'SELECT version_num FROM alembic_version;')" == 20261213_08 ]]
compose exec -T app python -m app.readiness
compose exec -T app python -m app.attachment_audit
echo 'Local verification passed; public network, login and restore acceptance remain separate.'
