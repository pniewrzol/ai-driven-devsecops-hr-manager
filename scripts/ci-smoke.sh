#!/usr/bin/env bash
# Disposable resources only: never mount a developer's database or upload folder.
set -euo pipefail
image=${1:?Usage: bash scripts/ci-smoke.sh IMAGE}
prefix="hr-smoke-$(date +%s)-$$"
container="$prefix-app"
instance="$prefix-instance"
uploads="$prefix-uploads"
cleanup() {
  docker rm -f "$container" >/dev/null 2>&1 || true
  docker volume rm "$instance" "$uploads" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker volume create "$instance" >/dev/null
docker volume create "$uploads" >/dev/null
start() {
  docker run -d --name "$container" \
    -p 127.0.0.1::8080 \
    --mount "type=volume,src=$instance,dst=/app/instance" \
    --mount "type=volume,src=$uploads,dst=/app/uploads" \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --cap-drop ALL --security-opt no-new-privileges=true "$image" >/dev/null
  local port
  port=$(docker port "$container" 8080/tcp | head -n 1)
  for _ in {1..40}; do
    if curl --fail --silent "http://$port/health" > /dev/null; then
      return 0
    fi
    sleep 1
  done
  docker logs "$container"
  return 1
}
start
docker exec "$container" python -c '
import os
import sqlite3
from pathlib import Path
assert os.getuid() == 10001, "Application must run as UID 10001"
assert Path("/app/instance/hr_leave.db").is_file(), "Database was not initialized"
with sqlite3.connect("/app/instance/hr_leave.db") as db:
    db.execute("CREATE TABLE ci_persistence_probe (value TEXT NOT NULL)")
    db.execute("INSERT INTO ci_persistence_probe VALUES (?)", ("persistent",))
for folder in ("instance", "uploads"):
    Path("/app", folder, "ci-sentinel").write_text("persistent")
try:
    Path("/app/app/ci-must-not-write").write_text("unexpected")
except PermissionError:
    pass
except OSError as exc:
    import errno
    assert exc.errno == errno.EROFS, exc
else:
    raise AssertionError("Application source must not be writable")
'
docker rm -f "$container" >/dev/null
start
docker exec "$container" python -c '
from pathlib import Path
import sqlite3
assert Path("/app/instance/hr_leave.db").is_file()
with sqlite3.connect("/app/instance/hr_leave.db") as db:
    assert db.execute("SELECT value FROM ci_persistence_probe").fetchone() == ("persistent",)
for folder in ("instance", "uploads"):
    assert Path("/app", folder, "ci-sentinel").read_text() == "persistent"
'
echo 'Smoke test passed: health, non-root user, read-only source, persistent data.'
