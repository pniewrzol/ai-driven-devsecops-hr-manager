"""Grant only the required UIDs read access to resolved Compose secret files."""
import json
from pathlib import Path
import subprocess
import sys

APP_NAMES = ("db_app_password", "keycloak_api_client_secret",
             "keycloak_iam_client_secret", "db_owner_password")
KEYCLOAK_NAMES = ("keycloak_db_password", "keycloak_bootstrap_admin_password",
                  "keycloak_api_client_secret", "keycloak_iam_client_secret")


def apply(config):
    grants = {10001: APP_NAMES, 1000: KEYCLOAK_NAMES}
    paths = {name: Path(config["secrets"][name]["file"])
             for names in grants.values() for name in names}
    if any(not path.is_file() for path in paths.values()):
        raise ValueError("A configured secret file is missing")
    if len({path.resolve() for path in paths.values()}) != len(paths):
        raise ValueError("Distinct secrets must not share a file")
    for uid, names in grants.items():
        subprocess.run(["setfacl", "-m", f"u:{uid}:r", "--",
                        *[str(paths[name]) for name in names]], check=True)


if __name__ == "__main__":
    apply(json.load(sys.stdin))
