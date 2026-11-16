#!/usr/bin/env bash
# Verify the split-store image using disposable PostgreSQL + SQLite volumes.
set -euo pipefail
image=${1:?Usage: bash scripts/ci-smoke.sh IMAGE}
prefix="hr-smoke-$(date +%s)-$$"
container="$prefix-app"
postgres="$prefix-postgres"
network="$prefix-net"
instance="$prefix-instance"
uploads="$prefix-uploads"
password="CiDisposableLabPassword2026"

cleanup() {
  docker rm -f "$container" "$postgres" >/dev/null 2>&1 || true
  docker volume rm "$instance" "$uploads" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$network" >/dev/null
docker volume create "$instance" >/dev/null
docker volume create "$uploads" >/dev/null

docker run -d --name "$postgres" --network "$network" \
  --network-alias auth-db -e POSTGRES_USER=hr_auth \
  -e POSTGRES_DB=hr_auth -e "POSTGRES_PASSWORD=$password" \
  postgres:17-alpine >/dev/null

for _ in {1..40}; do
  if docker exec "$postgres" pg_isready -U hr_auth -d hr_auth >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
docker exec "$postgres" pg_isready -U hr_auth -d hr_auth

start() {
  docker run -d --name "$container" --network "$network" \
    --publish 127.0.0.1::8080 \
    --env "AUTH_DATABASE_URL=postgresql+psycopg://hr_auth:$password@auth-db:5432/hr_auth" \
    --mount "type=volume,src=$instance,dst=/app/instance" \
    --mount "type=volume,src=$uploads,dst=/app/uploads" \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --cap-drop ALL --security-opt no-new-privileges=true "$image" >/dev/null
  local port
  port=$(docker port "$container" 8080/tcp | head -n 1)
  for _ in {1..40}; do
    if curl --fail --silent "http://$port/health" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  docker logs "$container"
  return 1
}

start
docker exec "$container" python -c '
import os, sqlite3
from pathlib import Path
from sqlalchemy import inspect
from app.database import engine, auth_engine, AuthSessionLocal
from app.models import Account
from app.auth import hash_password
assert os.getuid() == 10001
assert Path("/app/instance/hr_leave.db").is_file()
assert "employees" in inspect(engine).get_table_names()
assert "accounts" not in inspect(engine).get_table_names()
assert "accounts" in inspect(auth_engine).get_table_names()
assert "employees" not in inspect(auth_engine).get_table_names()
with AuthSessionLocal() as db:
    db.add(Account(email="smoke@example.test", role="ADMIN",
        password_hash=hash_password("ci-disposable-strong-password")))
    db.commit()
with sqlite3.connect("/app/instance/hr_leave.db") as db:
    db.execute("CREATE TABLE ci_persistence_probe (value TEXT NOT NULL)")
    db.execute("INSERT INTO ci_persistence_probe VALUES (?)", ("persistent",))
for folder in ("instance", "uploads"):
    Path("/app", folder, "ci-sentinel").write_text("persistent")
try:
    Path("/app/app/ci-must-not-write").write_text("unexpected")
except (PermissionError, OSError):
    pass
else:
    raise AssertionError("Application source must not be writable")
'
docker rm -f "$container" >/dev/null
start
docker exec "$container" python -c '
from pathlib import Path
import sqlite3
from sqlalchemy import select
from app.database import AuthSessionLocal
from app.models import Account
from app.auth import verify_password
with sqlite3.connect("/app/instance/hr_leave.db") as db:
    assert db.execute("SELECT value FROM ci_persistence_probe").fetchone() == ("persistent",)
with AuthSessionLocal() as db:
    account = db.scalar(select(Account).where(Account.email == "smoke@example.test"))
    assert account and verify_password("ci-disposable-strong-password", account.password_hash)
for folder in ("instance", "uploads"):
    assert Path("/app", folder, "ci-sentinel").read_text() == "persistent"
'
echo 'Smoke PASS: PostgreSQL auth + SQLite HR isolation, app UID 10001 and both stores persist.'
