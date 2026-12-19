"""P2 regression checks for all deployment variants and scoped ACL preflight."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("filename", ["compose.yaml", "compose.demo.yaml", "compose.remote-demo.yaml"])
def test_compose_least_privilege(filename):
    text = (ROOT / filename).read_text()
    postgres = text.split("x-postgres:", 1)[1].split("services:", 1)[0]
    keycloak = text.split("\n  keycloak:\n", 1)[1].split("\n  app:\n", 1)[0]
    caddy = text.split("\n  caddy:\n", 1)[1].split("\nnetworks:", 1)[0]
    for service in (postgres, keycloak, caddy):
        assert "cap_drop: [ALL]" in service
        assert 'security_opt: ["no-new-privileges:true"]' in service
    assert "cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, SETGID, SETUID]" in postgres
    assert 'user: "1000:0"' in keycloak and "cap_add:" not in keycloak
    assert "9000/health/ready" in keycloak
    assert "cap_add: [NET_BIND_SERVICE]" in caddy
    assert "ports:" not in keycloak
    entrypoint = (ROOT / "deploy/keycloak-entrypoint.sh").read_text()
    assert "su-exec" not in entrypoint and "chown" not in entrypoint
    assert 'exec /opt/keycloak/bin/kc.sh "$@"' in entrypoint


def test_acl_validates_all_files_before_granting(tmp_path):
    spec = importlib.util.spec_from_file_location("acl_helper", ROOT / "scripts/local-secret-acl.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    config = {"secrets": {}}
    for name in set(mod.APP_NAMES + mod.KEYCLOAK_NAMES):
        path = tmp_path / name
        path.touch()
        config["secrets"][name] = {"file": str(path)}
    (tmp_path / "keycloak_db_password").unlink()
    with patch.object(mod.subprocess, "run") as run:
        with pytest.raises(ValueError, match="missing"):
            mod.apply(config)
        run.assert_not_called()
    (tmp_path / "keycloak_db_password").touch()
    config["secrets"]["keycloak_db_password"] = config["secrets"]["db_owner_password"]
    with patch.object(mod.subprocess, "run") as run:
        with pytest.raises(ValueError, match="share a file"):
            mod.apply(config)
        run.assert_not_called()


def test_frontend_audit_checks_both_dependency_sets():
    assert "package-ecosystem: npm" in (ROOT / ".github/dependabot.yml").read_text()
    workflow = (ROOT / ".github/workflows/security-audit.yml").read_text()
    assert "bash scripts/ci-audit-frontend.sh" in workflow
    script = (ROOT / "scripts/ci-audit-frontend.sh").read_text()
    assert script.count("audit --package-lock-only --audit-level=high --json") == 2
    assert "cmp" in script and "--ignore-scripts" in script
