"""Normalize classic Docker config IDs and containerd single-image manifest IDs."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

MANIFEST_TYPES = {
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
}
CONFIG_TYPES = {
    "application/vnd.docker.container.image.v1+json",
    "application/vnd.oci.image.config.v1+json",
}
SOCKETS = ("/run/containerd/containerd.sock", "/run/docker/containerd/containerd.sock")


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", value) is not None


def read_manifest(digest):
    """Read immutable local content, never fetch a mutable tag or start a container."""
    if not valid_digest(digest):
        raise ValueError("Invalid manifest digest")
    for address in SOCKETS:
        if not Path(address).is_socket():
            continue
        result = subprocess.run(
            ["ctr", "--address", address, "--namespace", "moby", "content", "get", digest],
            capture_output=True, timeout=30, check=False,
        )
        if result.returncode == 0:
            return result.stdout
    raise ValueError("Cannot read local containerd manifest (ctr and socket access required)")


def config_id(image, repository_digest=None):
    """Return config digest, checking the raw manifest when Docker exposes its digest as Id.

    A manifest list/index is intentionally not accepted as a single-image manifest.
    The release currently builds one platform. Missing content fails closed.
    """
    image_id = image.get("Id")
    if not valid_digest(image_id):
        raise ValueError("Invalid local image ID")
    descriptor = image.get("Descriptor") or {}
    if descriptor.get("digest") != image_id and repository_digest != image_id:
        return image_id  # Classic image store reports the config digest directly.
    if descriptor.get("digest") != image_id or descriptor.get("mediaType") not in MANIFEST_TYPES:
        raise ValueError("Expected a single-image manifest descriptor")
    if repository_digest is not None and repository_digest != image_id:
        raise ValueError("Local manifest differs from repository digest")
    raw = read_manifest(image_id)
    if "sha256:" + hashlib.sha256(raw).hexdigest() != image_id:
        raise ValueError("Local manifest digest mismatch")
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] != 2
            or manifest.get("mediaType", descriptor["mediaType"]) != descriptor["mediaType"]
            or not isinstance(manifest.get("layers"), list)):
        raise ValueError("Invalid single-image manifest")
    config = manifest.get("config")
    if (not isinstance(config, dict) or config.get("mediaType") not in CONFIG_TYPES
            or not valid_digest(config.get("digest"))):
        raise ValueError("Invalid image config descriptor")
    return config["digest"]
