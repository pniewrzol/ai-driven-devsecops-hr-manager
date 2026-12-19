"""Install-time setup; never executable via the web interface."""
import getpass
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from uuid import UUID
from broker import QA, ORIGIN, HOST

def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    target = Path("/etc/hr-demo-control")
    if root.name != "hr-manager-remote-demo" or not (root / "compose.remote-demo.yaml").is_file():
        raise SystemExit("Oczekiwano istniejącego hr-manager-remote-demo")
    env = {}
    for line in (root / ".env").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")
    if env.get("HR_DOMAIN") != HOST:
        raise SystemExit("Niezgodna domena")
    def source(key, default):
        path = (root / env.get(key, default)).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise SystemExit("Nieprawidłowa ścieżka konfiguracji")
        return path
    ca = source("HR_LOCAL_CA_CERT_FILE", "deploy/local-ca/root.crt")
    secret = source("HR_KEYCLOAK_ADMIN_SECRET_FILE", "deploy/secrets/keycloak-bootstrap-admin-password")
    state_path = root / "deploy/secrets/qa-credentials.json"
    if state_path.is_symlink() or state_path.stat().st_mode & 0o077:
        raise SystemExit("Manifest QA wymaga trybu 0600")
    state = json.loads(state_path.read_text())
    if state["origin"] != ORIGIN or set(state["accounts"]) != set(QA):
        raise SystemExit("Nieprawidłowy manifest QA")
    ids = {u: str(UUID(state["accounts"][u]["id"])) for u in QA}
    if len(set(ids.values())) != len(QA):
        raise SystemExit("Powtórzone identyfikatory QA")
    password = getpass.getpass("Nowe hasło panelu (minimum 16 znaków): ")
    if len(password) < 16 or len(password) > 256 or password != getpass.getpass("Powtórz hasło: "):
        raise SystemExit("Hasło jest za krótkie lub niezgodne")
    salt = secrets.token_bytes(32)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64*1024**2).hex()
    os.umask(0o077)
    payloads = {"broker.json": json.dumps({"admin_user": env.get("HR_KEYCLOAK_ADMIN_USER", "kc-admin"), "qa_ids": ids}).encode(),
                "ca.crt": ca.read_bytes(), "kc-password": secret.read_bytes(),
                "web-password.json": json.dumps({"salt": salt.hex(), "hash": digest}).encode()}
    if not payloads["kc-password"].strip():
        raise SystemExit("Brak hasła bootstrap-admin.")
    for name, content in payloads.items():
        temp = target / (name + ".new")
        with temp.open("xb") as f:
            f.write(content)
        os.replace(temp, target / name)

if __name__ == "__main__":
    main()
