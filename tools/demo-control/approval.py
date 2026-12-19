"""Root-owned explicit deployment approval. Never trust live tags as approval."""
import json
import os
import re
import stat
from pathlib import Path
import tempfile

REPO = "ghcr.io/pniewrzol/ai-driven-devsecops-hr-manager"
SERVICES = {"app": "", "db": "-postgres", "identity-db": "-postgres",
            "keycloak": "-keycloak", "caddy": "-caddy"}


class ImageMismatch(RuntimeError):
    pass


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def read_json(path, protected=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        meta = os.fstat(file.fileno())
        if not stat.S_ISREG(meta.st_mode) or (protected and (meta.st_uid != 0 or meta.st_mode & 0o077)):
            raise ValueError("Unsafe approval file")
        raw = file.read(65537)
    if len(raw) > 65536:
        raise ValueError("Approval file too large")
    return json.loads(raw, object_pairs_hook=unique_pairs)


def validate_approval(data):
    if not isinstance(data, dict) or set(data) != {"revision", "images"}:
        raise ValueError("Invalid approval")
    if not isinstance(data["revision"], str) or not re.fullmatch(r"[a-f0-9]{40}", data["revision"]):
        raise ValueError("Full revision required")
    images = data["images"]
    if not isinstance(images, dict) or set(images) != set(SERVICES):
        raise ValueError("Exactly five services required")
    for service, suffix in SERVICES.items():
        ref = images[service]
        if not isinstance(ref, str) or not re.fullmatch(re.escape(REPO + suffix) + r"@sha256:[a-f0-9]{64}", ref):
            raise ValueError("Invalid image reference")
    if images["db"] != images["identity-db"]:
        raise ValueError("Database image mismatch")
    return data


def load_approval(path):
    return validate_approval(read_json(path, protected=True))


def write_approval(path, data):
    if os.geteuid() != 0:
        raise PermissionError("Root required")
    validate_approval(data)
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            os.fchmod(file.fileno(), 0o600)
            file.write((json.dumps(data, indent=2) + "\n").encode())
            file.flush()
            os.fsync(file.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
