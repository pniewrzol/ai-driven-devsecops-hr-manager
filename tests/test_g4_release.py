import copy
import json
from types import SimpleNamespace

import pytest

from scripts import g4_release as release


REV = "a" * 40


def manifest():
    return {"schema": 1, "revision": REV, "ready": True, "images": {
        key: {"tag": release.REPOSITORY + suffix + ":" + REV,
              "digest_ref": release.REPOSITORY + suffix + "@sha256:" + "b" * 64,
              "image_id": "sha256:" + "c" * 64}
        for key, suffix in release.SUFFIXES.items()}}


@pytest.mark.parametrize("failure", ["schema", "bool_schema", "ready", "revision", "missing", "extra", "foreign", "tag", "digest", "id", "duplicate"])
def test_invalid_manifest(tmp_path, failure):
    data = manifest()
    image = data["images"]["app"]
    if failure == "schema":
        data["schema"] = 2
    elif failure == "bool_schema":
        data["schema"] = True
    elif failure == "ready":
        data["ready"] = 1
    elif failure == "revision":
        data["revision"] = "d" * 40
    elif failure == "missing":
        del data["images"]["caddy"]
    elif failure == "extra":
        data["images"]["other"] = copy.deepcopy(image)
    elif failure == "foreign":
        image["digest_ref"] = "example.invalid/app@sha256:" + "b" * 64
    elif failure == "tag":
        image["tag"] = release.REPOSITORY + ":latest"
    elif failure == "digest":
        image["digest_ref"] = release.REPOSITORY + "@sha256:123"
    elif failure == "id":
        image["image_id"] = "sha256:123"
    path = tmp_path / "release.json"
    raw = json.dumps(data)
    if failure == "duplicate":
        raw = raw.replace('"schema": 1', '"schema": 1, "schema": 1')
    path.write_text(raw)
    with pytest.raises(ValueError):
        release.load_manifest(path, REV)


@pytest.mark.parametrize("failure", [None, "id", "digest"])
def test_digest_pulls_and_override(tmp_path, monkeypatch, failure):
    data = manifest()
    path = tmp_path / "release.json"
    path.write_text(json.dumps(data))
    images = release.load_manifest(path, REV)
    calls = []

    def docker(cmd, **kwargs):
        calls.append(cmd)
        assert kwargs["check"]
        if cmd[1] == "pull":
            return SimpleNamespace()
        ref = cmd[-1]
        entry = next(image for image in images.values() if image["digest_ref"] == ref)
        actual = {"Id": entry["image_id"], "RepoDigests": [ref]}
        if failure == "id":
            actual["Id"] = "sha256:" + "e" * 64
        if failure == "digest":
            actual["RepoDigests"] = []
        return SimpleNamespace(stdout=json.dumps([actual]))

    monkeypatch.setattr(release.subprocess, "run", docker)
    if failure:
        with pytest.raises(ValueError):
            release.check_images(images, pull=True)
        return
    release.check_images(images, pull=True)
    assert len(calls) == 8
    assert all("@sha256:" in cmd[-1] for cmd in calls)
    override = tmp_path / "images.json"
    release.write_override(images, override)
    services = json.loads(override.read_text())["services"]
    assert set(services) == set(release.SERVICES)
    assert services["db"] == services["identity-db"]
    assert all(service["pull_policy"] == "never" for service in services.values())
    with pytest.raises(FileExistsError):
        release.write_override(images, override)
