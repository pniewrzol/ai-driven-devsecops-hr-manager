"""Exercise the actual Bash context with a disposable fake Docker executable."""
import os
from pathlib import Path
import subprocess

from scripts import g4_release
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text('#!/bin/bash\nif [[ "$1 $2" == "context show" ]]; then echo default; else printf "%s\\n" "$@"; fi\n')
    docker.chmod(0o755)
    for name in list(os.environ):
        if name.startswith(("HR_", "COMPOSE_")) or name in ("DOCKER_HOST", "DOCKER_CONTEXT", "PYTHONOPTIMIZE"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    target = tmp_path / "deployment"
    target.mkdir()
    (target / ".env").touch()
    (target / "compose.remote-demo.yaml").touch()
    return target


def invoke(target):
    return subprocess.run(["bash", "-ec", 'source "$1"; g4_init "$2"; compose ps',
                           "test", str(ROOT / "scripts/g4-common.sh"), str(target)],
                          capture_output=True, text=True)


def test_context_uses_explicit_project(deployment):
    result = invoke(deployment)
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["compose", "--env-file", ".env", "-p",
        "hr-manager-remote-demo", "-f", "compose.remote-demo.yaml", "ps"]


def test_context_uses_override(deployment):
    (deployment / ".g4-images.json").write_text("{}")
    result = invoke(deployment)
    assert result.returncode == 0
    assert result.stdout.splitlines()[-3:] == ["-f", ".g4-images.json", "ps"]


def test_context_rejects_dangling_override(deployment):
    (deployment / ".g4-images.json").symlink_to(deployment / "missing")
    assert invoke(deployment).returncode == 2


def test_context_rejects_ambient_override(deployment, monkeypatch):
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "wrong")
    assert invoke(deployment).returncode == 2


def test_override_contract(tmp_path):
    import json
    images = {key: {"digest_ref": g4_release.REPOSITORY + suffix + "@sha256:" + "a" * 64}
              for key, suffix in g4_release.SUFFIXES.items()}
    path = tmp_path / "override.json"
    g4_release.write_override(images, path)
    g4_release.validate_override(images, path)
    data = json.loads(path.read_text())
    data["services"]["app"]["pull_policy"] = "always"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        g4_release.validate_override(images, path)
