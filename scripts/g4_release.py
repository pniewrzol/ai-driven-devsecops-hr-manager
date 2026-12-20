"""Validate an operator-approved CI release manifest without changing live services."""
import argparse
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .image_identity import config_id
else:
    from image_identity import config_id

REPOSITORY = "ghcr.io/pniewrzol/ai-driven-devsecops-hr-manager"
SUFFIXES = {"app": "", "postgres": "-postgres", "keycloak": "-keycloak", "caddy": "-caddy"}
SERVICES = {"app": "app", "db": "postgres", "identity-db": "postgres", "keycloak": "keycloak", "caddy": "caddy"}


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_manifest(path, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("An approved full commit SHA is required")
    with path.open("rb") as file:
        raw = file.read(65537)
    if len(raw) > 65536:
        raise ValueError("Manifest is too large")
    data = json.loads(raw, object_pairs_hook=unique_pairs)
    if not isinstance(data, dict) or set(data) != {"schema", "revision", "ready", "images"}:
        raise ValueError("Unexpected manifest fields")
    if type(data["schema"]) is not int or data["schema"] != 1 or data["ready"] is not True or data["revision"] != revision:
        raise ValueError("Manifest schema, readiness or revision mismatch")
    images = data["images"]
    if not isinstance(images, dict) or set(images) != set(SUFFIXES):
        raise ValueError("Exactly four release images are required")
    for key, suffix in SUFFIXES.items():
        name = REPOSITORY + suffix
        image = images[key]
        if not isinstance(image, dict) or set(image) != {"tag", "image_id", "digest_ref"}:
            raise ValueError(f"{key}: invalid image fields")
        if image["tag"] != name + ":" + revision:
            raise ValueError(f"{key}: unexpected repository or tag")
        if not isinstance(image["image_id"], str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", image["image_id"]):
            raise ValueError(f"{key}: invalid image ID")
        if not isinstance(image["digest_ref"], str) or not re.fullmatch(re.escape(name) + r"@sha256:[a-f0-9]{64}", image["digest_ref"]):
            raise ValueError(f"{key}: invalid digest reference")
    return images


def check_images(images, pull=False):
    local_ids = {}
    for key, image in images.items():
        ref = image["digest_ref"]
        if pull:
            subprocess.run(["docker", "pull", ref], check=True)
        result = subprocess.run(["docker", "image", "inspect", ref], check=True, capture_output=True, text=True)
        actual, = json.loads(result.stdout)
        if ref not in actual.get("RepoDigests", []):
            raise ValueError(f"{key}: repository digest mismatch")
        if config_id(actual, ref.rsplit("@", 1)[1]) != image["image_id"]:
            raise ValueError(f"{key}: downloaded image differs from approved manifest")
        local_ids[key] = actual["Id"]
    return local_ids


def check_container(service, row, images, local_ids):
    """Bind the running container to the exact verified digest and image identity."""
    key = SERVICES[service]
    expected = images[key]
    if (row["Config"]["Image"] != expected["digest_ref"]
            or row["Image"] not in (local_ids[key], expected["image_id"])):
        raise ValueError(f"{service}: container does not use approved image")
    if row["State"]["Running"] is not True:
        raise ValueError(f"{service}: container is not running")
    if service != "caddy" and row["State"].get("Health", {}).get("Status") != "healthy":
        raise ValueError(f"{service}: container is not healthy")


def expected_override(images):
    return {"services": {service: {"image": images[key]["digest_ref"], "pull_policy": "never"}
                         for service, key in SERVICES.items()}}


def validate_override(images, path):
    with path.open(encoding="utf-8") as file:
        if json.load(file, object_pairs_hook=unique_pairs) != expected_override(images):
            raise ValueError("Override differs from approved manifest")


def write_override(images, path):
    # JSON is a valid Compose configuration. No interpolation or mutable tags.
    override = expected_override(images)
    with path.open("x", encoding="utf-8") as file:
        json.dump(override, file, indent=2)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("revision", help="Full approved SHA from successful main CI")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--pull", action="store_true", help="Pull by digest and verify local IDs")
    modes.add_argument("--check-local", action="store_true", help="Verify existing local images")
    parser.add_argument("--override", type=Path, help="New digest-pinned Compose override (requires image verification)")
    args = parser.parse_args()
    if args.override and not (args.pull or args.check_local):
        parser.error("--override requires --pull or --check-local")
    try:
        images = load_manifest(args.manifest, args.revision)
        if args.pull or args.check_local:
            check_images(images, pull=args.pull)
        if args.override:
            write_override(images, args.override)
    except (ValueError, OSError, subprocess.SubprocessError, KeyError) as error:
        parser.exit(1, f"Release rejected: {error}\n")
    print("Manifest structure valid" + ("; image IDs and digests verified" if args.pull or args.check_local else "; images not verified"))
    print("CI provenance and operator approval must be checked separately. No services changed.")


if __name__ == "__main__":
    main()
