"""Re-read one complete registry set. Never push, rebuild, retag or deploy."""
import argparse
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .image_identity import config_id
else:
    from image_identity import config_id

IMAGES = {
    "app": ("hr-leave-manager:ci", ""),
    "postgres": ("hr-postgres:local", "-postgres"),
    "keycloak": ("hr-keycloak:local", "-keycloak"),
    "caddy": ("hr-caddy:local", "-caddy"),
}


def inspect_image(ref):
    result = subprocess.run(["docker", "image", "inspect", ref], check=True,
                            capture_output=True, text=True)
    image, = json.loads(result.stdout)
    return image


def verify(repository, revision, output):
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or output.exists():
        raise ValueError("Expected a complete commit SHA and a new output file")
    expected = {key: config_id(inspect_image(local)) for key, (local, _) in IMAGES.items()}
    images = {}
    for key, (_, suffix) in IMAGES.items():
        name = repository + suffix
        tag = f"{name}:{revision}"
        subprocess.run(["docker", "pull", tag], check=True)
        actual = inspect_image(tag)
        refs = {ref for ref in actual["RepoDigests"] if ref.startswith(name + "@")}
        if len(refs) != 1 or not re.fullmatch(r"sha256:[a-f0-9]{64}", next(iter(refs)).split("@")[-1]):
            raise ValueError(f"{key}: missing or ambiguous digest")
        ref = refs.pop()
        if config_id(actual, ref.rsplit("@", 1)[1]) != expected[key]:
            raise ValueError(f"{key}: registry image differs from the validated image")
        images[key] = {"tag": tag, "digest_ref": ref, "image_id": expected[key]}
    # CI publishes only this file, and only after all four checks succeed.
    manifest = {"schema": 1, "revision": revision, "ready": True, "images": images}
    with output.open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(args.repository, args.revision, args.output)
