"""Explicitly approve verified deployment images from a CI release manifest."""
import argparse
import fcntl
import os
import re
from pathlib import Path

from approval import REPO, read_json, load_approval, validate_approval, write_approval
from broker import ETC, STATE, SERVICES, container

KEYS = {"app": "app", "keycloak": "keycloak", "db": "postgres", "identity-db": "postgres", "caddy": "caddy"}


def candidate(previous, manifest, revision, selected):
    if set(manifest) != {"schema", "revision", "ready", "images"} or type(manifest["schema"]) is not int or manifest["schema"] != 1 or manifest["ready"] is not True or manifest["revision"] != revision:
        raise ValueError("Invalid release manifest")
    if set(manifest["images"]) != set(KEYS.values()):
        raise ValueError("Invalid release image set")
    for key, item in manifest["images"].items():
        suffix = "" if key == "app" else "-" + key
        if not isinstance(item, dict) or set(item) != {"tag", "image_id", "digest_ref"}:
            raise ValueError("Invalid image fields")
        if item["tag"] != REPO + suffix + ":" + revision or not isinstance(item["image_id"], str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", item["image_id"]) or not isinstance(item["digest_ref"], str) or not re.fullmatch(re.escape(REPO + suffix) + r"@sha256:[a-f0-9]{64}", item["digest_ref"]):
            raise ValueError("Invalid image manifest")
    if ("db" in selected) != ("identity-db" in selected) or "app" not in selected:
        raise ValueError("Approve app and both databases together when changing postgres")
    result = {"revision": revision, "images": dict(previous["images"])}
    for service in selected:
        item = manifest["images"][KEYS[service]]
        suffix = "" if service == "app" else "-" + KEYS[service]
        if item["tag"] != REPO + suffix + ":" + revision:
            raise ValueError("Invalid release tag")
        result["images"][service] = item["digest_ref"]
    return validate_approval(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--services", nargs="+", choices=SERVICES, default=list(SERVICES))
    parser.add_argument("--confirm-verified-release", action="store_true", required=True,
                        help="CI provenance, manifest and image IDs were independently verified")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Root required")
    path = ETC / "approved.json"
    with (STATE / "operations.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = candidate(load_approval(path), read_json(args.manifest), args.revision, args.services)
        # Check running service references before changing the approved state.
        for service in SERVICES:
            container(service, result)
        write_approval(path, result)
    print("Approved deployment references updated. No containers changed.")


if __name__ == "__main__":
    main()
