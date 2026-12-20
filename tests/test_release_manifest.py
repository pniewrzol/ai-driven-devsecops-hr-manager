import json
from subprocess import CalledProcessError

import pytest

from scripts import verify_release as release


@pytest.mark.parametrize("failure", [None, "missing", "different", "ambiguous", "invalid"])
def test_only_complete_verified_release_has_manifest(monkeypatch, tmp_path, failure):
    repository, sha = "localhost:5000/demo", "a" * 40
    output = tmp_path / "release.json"
    pulled = []
    digest = "sha256:" + "b" * 64
    config = "sha256:" + "d" * 64

    def pull(cmd, check):
        assert cmd[:2] == ["docker", "pull"] and check
        pulled.append(cmd[2])
        if len(pulled) == 4 and failure == "missing":
            raise CalledProcessError(1, cmd)

    def inspect(ref):
        if ref in [local for local, _ in release.IMAGES.values()]:
            return {"Id": config}
        assert ref == pulled[-1]
        name = ref.split("@")[0].removesuffix(":" + sha)
        image = {"Id": config, "RepoDigests": [name + "@" + digest, "other@" + digest]}
        if len(pulled) == 4:
            if failure == "different":
                image["Id"] = "sha256:" + "c" * 64
            if failure == "ambiguous":
                image["RepoDigests"].append(name + "@sha256:" + "c" * 64)
            if failure == "invalid":
                image["RepoDigests"] = [name + "@sha256:partial"]
        return image

    monkeypatch.setattr(release.subprocess, "run", pull)
    monkeypatch.setattr(release, "inspect_image", inspect)
    if failure:
        with pytest.raises((ValueError, CalledProcessError)):
            release.verify(repository, sha, output)
        assert not output.exists()
        return
    release.verify(repository, sha, output)
    data = json.loads(output.read_text())
    assert data["ready"] and data["revision"] == sha
    assert set(data["images"]) == {"app", "postgres", "keycloak", "caddy"}
    assert pulled == [repository + suffix + ":" + sha for suffix in ("", "-postgres", "-keycloak", "-caddy")]
    for image in data["images"].values():
        assert image["image_id"] == config
        assert image["digest_ref"] == image["tag"].removesuffix(":" + sha) + "@" + digest
    with pytest.raises(ValueError):
        release.verify(repository, sha, output)
