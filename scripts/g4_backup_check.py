"""Read-only integrity gate for an operator-trusted G4 backup; not a restore test."""
import argparse
import hashlib
from pathlib import Path
import re
import stat

FILES = {"revision", "images.txt", "images.tar", "hr.dump", "hr-globals.sql",
         "identity.dump", "identity-globals.sql", "schema", "uploads.tar",
         "caddy-data.tar", "caddy-config.tar", "config.tar", "hr.toc", "identity.toc"}
SERVICES = {"app", "db", "identity-db", "keycloak", "caddy"}


def regular(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Not a regular file: {path.name}")
    return path


def verify(root):
    if regular(root / "CAPTURE_COMPLETE").read_text() != "capture complete; restore not tested\n":
        raise ValueError("Missing or invalid completion marker")
    checks = {}
    for line in regular(root / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9.\-]+)", line)
        if not match or match[2] not in FILES or match[2] in checks:
            raise ValueError("Unexpected or duplicate checksum entry")
        checks[match[2]] = match[1]
    if set(checks) != FILES:
        raise ValueError("Incomplete checksum list")
    for name, expected in checks.items():
        path = regular(root / name)
        if not path.stat().st_size:
            raise ValueError(f"Empty backup component: {name}")
        with path.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Checksum mismatch: {name}")
    revision = (root / "revision").read_text().strip()
    schema = (root / "schema").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"[0-9]{8}_[0-9]{2}", schema):
        raise ValueError("Invalid source revision or schema")
    images = {}
    for line in (root / "images.txt").read_text().splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] not in SERVICES or parts[0] in images or not re.fullmatch(r"sha256:[a-f0-9]{64}", parts[1]):
            raise ValueError("Invalid source image record")
        images[parts[0]] = parts[1]
    if set(images) != SERVICES:
        raise ValueError("Incomplete source image records")
    return revision, schema


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    try:
        revision, schema = verify(args.backup)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Backup rejected: {error}\n")
    print(f"Integrity verified: {revision}, schema {schema}. Restore not tested.")
