"""Feedback P1: security defaults, developer opt-in and local secret ACLs."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.main import app, documentation_options, PORTAL_CSP

ROOT = Path(__file__).resolve().parents[1]


def test_documentation_disabled_by_default(monkeypatch):
    monkeypatch.delenv("HR_ENABLE_OPENAPI", raising=False)
    assert documentation_options() == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    client = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_documentation_explicit_developer_opt_in(monkeypatch):
    monkeypatch.setenv("HR_ENABLE_OPENAPI", "true")
    client = TestClient(FastAPI(**documentation_options()))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 200
    monkeypatch.setenv("HR_ENABLE_OPENAPI", "yes")
    assert documentation_options()["openapi_url"] is None


def test_portal_security_headers_are_enforced():
    client = TestClient(app)
    for path in ("/portal", "/health", "/missing"):
        response = client.get(path)
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert response.headers["Content-Security-Policy"] == PORTAL_CSP
    assert "'unsafe-inline'" not in PORTAL_CSP and "'unsafe-eval'" not in PORTAL_CSP
    assert "connect-src 'self'" in PORTAL_CSP


def test_public_proxy_blocks_docs_and_preserves_iam_policy():
    proxy = (ROOT / "deploy/Caddyfile.remote").read_text()
    assert "Strict-Transport-Security" in proxy
    assert "@api_docs path /docs /docs/* /redoc /redoc/* /openapi.json /openapi.json/*" in proxy
    assert "handle @api_docs {\n        respond 404" in proxy
    # The portal's CSP must not be copied over the Keycloak response.
    assert "Content-Security-Policy" not in proxy
    for name in ("compose.demo.yaml", "compose.remote-demo.yaml"):
        assert 'HR_ENABLE_OPENAPI: "false"' in (ROOT / name).read_text()


def test_acl_only_grants_required_files(tmp_path):
    spec = importlib.util.spec_from_file_location("local_secret_acl", ROOT / "scripts/local-secret-acl.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    config = {"secrets": {}}
    for name in set(mod.APP_NAMES + mod.KEYCLOAK_NAMES):
        path = tmp_path / name
        path.touch()
        config["secrets"][name] = {"file": str(path)}
    with patch.object(mod.subprocess, "run") as call:
        from unittest.mock import call as expected
        mod.apply(config)
        assert call.call_args_list == [
            expected(["setfacl", "-m", "u:10001:r", "--", *[str(tmp_path / name) for name in mod.APP_NAMES]], check=True),
            expected(["setfacl", "-m", "u:1000:r", "--", *[str(tmp_path / name) for name in mod.KEYCLOAK_NAMES]], check=True),
        ]


def test_scenario_never_shifts_past_ninety_days():
    from datetime import date, timedelta
    import pytest
    spec = importlib.util.spec_from_file_location("hr_operations", ROOT / "tools/demo-control/hr_operations.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    today = date(2026, 12, 19)
    final = today + timedelta(days=90)
    with patch.object(mod, "working_days", return_value=[]) as working_days:
        with pytest.raises(mod.NoWorkingDayError):
            mod.plan(None, {}, {"today": today.isoformat(), "date": final.isoformat(), "scenario": "mixed"})
        working_days.assert_called_once_with(None, final, final)
