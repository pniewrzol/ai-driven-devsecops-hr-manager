"""Grant UID 10001 read access to resolved local Compose secrets, never print contents."""
import json
from pathlib import Path
import subprocess
import sys

NAMES = ("db_app_password", "keycloak_api_client_secret",
         "keycloak_iam_client_secret", "db_owner_password")


def apply(config):
    files = [Path(config["secrets"][name]["file"]) for name in NAMES]
    if any(not path.is_file() for path in files):
        raise ValueError("A configured secret file is missing")
    subprocess.run(["setfacl", "-m", "u:10001:r", "--", *map(str, files)], check=True)


if __name__ == "__main__":
    apply(json.load(sys.stdin))
